# LocalStack parity

What differs when this sample runs on LocalStack instead of AWS, what it breaks, and how to work around it.

Checked on 2026-10-30 with LocalStack Pro from `main` (`561cf80012`), both in Docker with the source mounted and in host mode. AgentCore no longer needs a feature flag. The AWS side is the last full golden run in `us-west-2`.

## Summary

| | AWS | LocalStack |
|---|---|---|
| `make deploy`, `make seed`, `make web` | Pass | Pass |
| Golden tickets | 19/19 | 19/19 on the first attempt, same outcome for every ticket |
| Change a runtime setting and deploy again | Pass | Fails (P2) |
| Specialist agent (`enable_specialist_agent`) | Pass | Deploy fails (P3) |
| Stop session (`enable_stop_session`) | Pass | Check fails (P4) |
| Long-term memory (`enable_long_term_memory`) | Pass | Check fails (P5) |

The 19 golden tickets end in the same status on both targets. One ticket differs only in which read-only lookup tools the model chose.

## Gaps

| ID | Area | AWS | LocalStack | Impact on this sample | Workaround | Test marker | Tracking |
|---|---|---|---|---|---|---|---|
| P2 | Runtime: `UpdateAgentRuntime` | Updates the runtime in place. | `501 InternalFailure`: "the UpdateAgentRuntime operation ... is not currently supported by LocalStack". | `make deploy` fails after any change to the runtime: model id, environment variables, feature flags, lifecycle. | Replace the runtime: `lstk terraform apply -replace=module.agent.aws_bedrockagentcore_agent_runtime.support ...`, or `make destroy` and deploy again. A new agent image already replaces the runtime. | None (deploy step) | AWS-2579 |
| P3 | Gateway: runtime targets | A gateway with no protocol type can have an AgentCore Runtime target. | `CreateGatewayTarget` with an `http.agentcoreRuntime` target answers `500 InternalError` (`KeyError: 'mcp'`). The Terraform provider retries the 500 and hangs. A gateway with no protocol type answers `UnknownOperationException` to every request. | The specialist agent cannot be deployed. | Keep `enable_specialist_agent` off. | `parity_gap("P3")` on `test_returns_go_through_the_specialist` | AWS-2101 |
| P4 | Runtime: `StopRuntimeSession` | Stops the session and its container. | Not implemented. `POST /runtimes/<arn>/stopruntimesession` answers `500` with `OperationNotFoundParserError` for `bedrock-agentcore-control`. | Escalated and closed tickets keep their session until it expires. The invoker logs the failure and goes on, so tickets are not affected. | Keep `enable_stop_session` off. | `parity_gap("P4")` on `test_escalation_stops_the_agent_session` | AWS-1800 |
| P5 | Memory: long-term memory | Strategies extract preferences and facts from events. `ListMemoryRecords` and `RetrieveMemoryRecords` return them. | Strategies are created, but no records are extracted. `RetrieveMemoryRecords` and `ListMemoryRecords` answer `501 InternalFailure` ("not currently supported by LocalStack"). | The agent loads no customer facts. It logs the failed lookup and goes on. | Keep `enable_long_term_memory` off. | `parity_gap("P5")` on `test_long_term_memory_carries_preferences_to_the_next_ticket` | AWS-2095, AWS-2096, AWS-2097 |
| P6 | Runtime: idle timeout | A session stops after `idleRuntimeSessionTimeout` (300 s here) without requests. | Only `maxLifetime` (900 s) is enforced. | After a full golden run, 24 agent containers were still up, some idle for 10 minutes. Each one stays up for 15 minutes. | Remove leftover containers: `docker rm -f $(docker ps -aq --filter name=ls-agentcore)`. | None | AWS-2580 |
| P7 | Gateway: inbound JWT | The gateway rejects requests without a valid token from the allowed Cognito client (401). | The `CUSTOM_JWT` authorizer is ignored. Requests with no token or a wrong token get the tools. | A wrong token URL, client or scope only shows on AWS. | None. Test authorization on AWS. | None | AWS-2581 |
| P8 | ECR: `GetAuthorizationToken` | Always returns one token for the account registry. | Returns an empty list until the Region has a repository. The AWS provider panics on it (`index out of range [0] with length 0`). | `make deploy` failed on a fresh LocalStack. | Fixed in the sample: the token data source depends on the repository. | None | AWS-2303 |
| P9 | Cognito: OAuth token endpoint | `https://<domain>.auth.<region>.amazoncognito.com/oauth2/token` | Served only at `<endpoint>/_aws/cognito-idp/oauth2/token`, not on the user pool domain. | The agent needs a different token URL on each target. | Fixed in the sample: Terraform picks the token URL by target. | None | AWS-2582 (fix in review) |

## Fixed in LocalStack

| ID | Area | Was | Fixed by |
|---|---|---|---|
| P1 | Runtime: credentials and endpoint | The agent container got no AWS credentials and no `AWS_ENDPOINT_URL`, so every agent turn failed with `NoCredentialsError`. Now the container gets temporary credentials for the execution role and the LocalStack endpoint. | AWS-2578 |

## How the markers work

`@pytest.mark.parity_gap("P3")` turns a test into `xfail(strict=True)`, but only when `TARGET=localstack`. On AWS the mark does nothing. When LocalStack fixes a gap, the marked test passes on LocalStack and the run fails. Then remove the mark and update this file.

## Notes

- The agent container gets the LocalStack endpoint only when the LocalStack DNS server runs. Docker mode runs it. In host mode (`localstack.runtime.main`), keep the DNS server on (do not set `DNS_ADDRESS=0`), set `DNS_RESOLVE_IP` to the address of `host.docker.internal` as containers see it, and use an `EXTERNAL_SERVICE_PORTS_START`/`EXTERNAL_SERVICE_PORTS_END` range that no other LocalStack holds. Each agent session takes one of those host ports.
- `make` runs Terraform with `lstk terraform`, which reaches the AgentCore endpoints. `tflocal` is deprecated.
- The agent calls OpenRouter on the internet on both targets.
