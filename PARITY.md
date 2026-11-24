# LocalStack parity

What differs when this sample runs on LocalStack instead of AWS, what it breaks, and how to work around it.

Checked on 2026-11-24 with LocalStack Pro from `main` (`5720f0d26b`, the source of that day's `localstack/localstack-pro:dev` image), in Docker with the source mounted. AgentCore needs no feature flag. The AWS side is the last full golden run in `us-west-2`.

## Summary

| | AWS | LocalStack |
|---|---|---|
| `make deploy`, `make seed`, `make web` | Pass | Pass |
| Golden tickets | 19/19 | 19/19 on the first attempt, same outcome for every ticket |
| Change a runtime setting and deploy again | Pass | Pass. The runtime is updated in place and gets a new version. |
| Specialist agent (`enable_specialist_agent`) | Pass | Pass |
| Stop session (`enable_stop_session`) | Pass | Pass |
| Long-term memory (`enable_long_term_memory`) | Pass | Check fails (P5) |

## Gaps

| ID | Area | AWS | LocalStack | Impact on this sample | Workaround | Test marker | Tracking |
|---|---|---|---|---|---|---|---|
| P5 | Memory: long-term memory | `USER_PREFERENCE` and `SEMANTIC` strategies extract records from events. `RetrieveMemoryRecords` returns them by relevance. | Only `SEMANTIC` extraction runs, and only when Bedrock has a real model behind it (`BEDROCK_INFERENCE_ENDPOINT`). In the default mock mode every extraction fails with "Memory extraction failed ... (JSONDecodeError); check the Bedrock model configuration". `USER_PREFERENCE` records never appear. `RetrieveMemoryRecords` only finds records whose namespace ends in `/`; this sample's namespaces (`/customers/{actorId}/facts`) do not, so retrieval returns nothing while `ListMemoryRecords` lists the records. | The agent loads no customer facts. The check waits for preference records and fails. | Keep `enable_long_term_memory` off. | `parity_gap("P5")` on `test_long_term_memory_carries_preferences_to_the_next_ticket` | AWS-2095, AWS-2096, AWS-2097 |
| P7 | Gateway: inbound JWT | The gateway rejects requests without a valid token from the allowed Cognito client (401). | The `CUSTOM_JWT` authorizer is stored, not enforced. `tools/list` with no token or a wrong token answers 200 with the tools. | A wrong token URL, client or scope only shows on AWS. | None. Test authorization on AWS. | None | AWS-2581 |

## Fixed in LocalStack

| ID | Area | Was | Now | Tracking |
|---|---|---|---|---|
| P1 | Runtime: credentials and endpoint | The agent container got no AWS credentials and no `AWS_ENDPOINT_URL`, so every agent turn failed with `NoCredentialsError`. | The container gets temporary credentials for the execution role and the LocalStack endpoint. | AWS-2578 |
| P2 | Runtime: `UpdateAgentRuntime` | `501 InternalFailure`, so `make deploy` failed after any change to the runtime. | The runtime is updated in place. Each update adds a version (`ListAgentRuntimeVersions` returned `2`, `1`). | AWS-2579 |
| P3 | Gateway: runtime targets | `CreateGatewayTarget` with an `http.agentcoreRuntime` target answered `500` (`KeyError: 'mcp'`), and the Terraform provider hung. | The target is created on a gateway with no protocol type, and `<gateway URL>/<target>/invocations` reaches the runtime. The sample used to build the specialist URL with the AWS domain; it now takes the URL the gateway reports. | AWS-2101 |
| P4 | Runtime: `StopRuntimeSession` | `500` with `OperationNotFoundParserError`. | The session stops, and the escalation check passes. | AWS-1800 |
| P6 | Runtime: idle timeout | Only `maxLifetime` (900 s) was enforced, so idle containers stayed up for 15 minutes. | Five idle sessions were gone 6 minutes after their last request (`idleRuntimeSessionTimeout` is 300 s here). | AWS-2580 |
| P8 | ECR: `GetAuthorizationToken` | An empty list until the Region had a repository. The AWS provider panicked on it. | A token is returned in a Region with no repositories. The sample keeps its `depends_on` on the repository; it does no harm. | AWS-2303 (still open in Linear) |
| P9 | Cognito: OAuth token endpoint | Served only at `<endpoint>/_aws/cognito-idp/oauth2/token`. | Also served on the user pool domain, `http://<prefix>.auth.<region>.localhost.localstack.cloud:4566/oauth2/token`. The sample still uses the path, which keeps working. | AWS-2582 |

## How the markers work

`@pytest.mark.parity_gap("P5")` turns a test into `xfail(strict=True)`, but only when `TARGET=localstack`. On AWS the mark does nothing. When LocalStack fixes a gap, the marked test passes on LocalStack and the run fails. Then remove the mark and update this file. `pytest --runxfail` shows the real result of a marked test.

## Notes

- Long-term memory extraction on LocalStack needs Bedrock pointed at a model server: start LocalStack with `BEDROCK_INFERENCE_ENDPOINT`, `BEDROCK_INFERENCE_API_KEY`, `BEDROCK_DEFAULT_MODEL` and `BEDROCK_DEFAULT_EMBEDDING_MODEL`. OpenRouter serves both a chat model and `amazon/titan-embed-text-v2`.
- Agent containers are named `ls-agentcore-<runtime>-<endpoint>-v<version>-<session>`. Idle sessions now stop on their own.
- The agent container gets the LocalStack endpoint only when the LocalStack DNS server runs. Docker mode runs it. In host mode (`localstack.runtime.main`), keep the DNS server on (do not set `DNS_ADDRESS=0`), set `DNS_RESOLVE_IP` to the address of `host.docker.internal` as containers see it, and use an `EXTERNAL_SERVICE_PORTS_START`/`EXTERNAL_SERVICE_PORTS_END` range that no other LocalStack holds. Each agent session takes one of those host ports. Host mode was last checked on 2026-10-30.
- `make` runs Terraform with `lstk terraform`, which reaches the AgentCore endpoints. `tflocal` is deprecated.
- The agent calls OpenRouter on the internet on both targets.
