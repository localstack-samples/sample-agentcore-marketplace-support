import mark from "../assets/localstack-mark.svg";
import wordmark from "../assets/localstack-wordmark.svg";

/** LocalStack logo lockup from the Website & Docs library (40px tall). */
export default function Logo() {
  return (
    <>
      <img src={mark} alt="" width={40} height={40} />
      <img src={wordmark} alt="LocalStack" width={118} height={40} className="wordmark" />
    </>
  );
}
