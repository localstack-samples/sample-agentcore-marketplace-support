import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import arrowLeft from "../assets/icon-arrow-left.svg";

export default function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="back-link">
      <span className="icon" aria-hidden="true">
        <img src={arrowLeft} alt="" />
      </span>
      {children}
    </Link>
  );
}
