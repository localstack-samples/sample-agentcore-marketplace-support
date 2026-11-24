import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { consoleApi } from "../api";
import BackLink from "../components/BackLink";
import Trace from "../components/Trace";
import { useEventLog } from "../hooks";

export default function TracePage() {
  const { id = "" } = useParams();
  const { events } = useEventLog(id, consoleApi.events, 1_000);
  const [bigScreen, setBigScreen] = useState(true);
  const end = useRef<HTMLDivElement>(null);
  // scrollIntoView returns a Promise in recent browsers, and an effect must not return one.
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [events.length]);
  return (
    <div className="stack">
      <div className="page-header">
        <BackLink to={`/console/tickets/${id}`}>Ticket</BackLink>
        <div className="title-row">
          <h1>Live agent trace</h1>
          <label className="row">
            <input type="checkbox" checked={bigScreen} onChange={(event) => setBigScreen(event.target.checked)} />
            Big screen
          </label>
        </div>
      </div>
      <Trace events={events} bigScreen={bigScreen} />
      <div ref={end} />
    </div>
  );
}
