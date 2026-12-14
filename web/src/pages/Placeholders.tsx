import { useParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { ComingSoon } from "../components/States";

export function Alerts() {
  return (
    <>
      <PageHeader
        step={2}
        title="Things to check"
        purpose="The unusual numbers AEGIS found, with the most important at the top. Pick one to see why it was flagged."
      />
      <ComingSoon>
        The list of alerts, the filters and the chart for each alert arrive in the next batch.
      </ComingSoon>
    </>
  );
}

export function Decide() {
  const { alertId } = useParams();
  return (
    <>
      <PageHeader
        step={3}
        title="You decide"
        purpose="Look at the alert, choose what it means, and say why. Your decision is saved in the proof folder and never erased."
      />
      <ComingSoon>
        The 4 choices (Real problem, Normal movement, False alarm, Decide later) and the form arrive in a later batch.
        {alertId && (
          <span className="auditor mt-2 block">
            Technical detail for auditors: alert <span className="mono">{alertId}</span>
          </span>
        )}
      </ComingSoon>
    </>
  );
}

export function Proof() {
  return (
    <>
      <PageHeader
        step={4}
        title="Proof folder"
        purpose="Everything AEGIS did is saved here, so anyone can check it later or run it again."
      />
      <ComingSoon>
        What's inside the folder, "Check nothing was changed" and "Run it again and compare" arrive in a later batch.
      </ComingSoon>
    </>
  );
}

export function Practice() {
  return (
    <>
      <PageHeader
        title="Practice results"
        purpose="We hid mistakes in a copy of the data and locked the answer card away. AEGIS searched without seeing it. Then we open the card and compare."
      />
      <ComingSoon>Hidden mistakes found, mistake by mistake, arrive in a later batch.</ComingSoon>
    </>
  );
}

export function Checks() {
  return (
    <>
      <PageHeader title="All past checks" purpose="Every check that was run, newest first. Open one to work on it." />
      <ComingSoon>The searchable list of past checks arrives in a later batch.</ComingSoon>
    </>
  );
}

export function TimingTest() {
  return (
    <>
      <PageHeader
        title="Reviewer timing test"
        purpose="Measure how long a reviewer takes to decide on alerts with a bare list and with AEGIS explanations."
      />
      <ComingSoon>Setting up a test, the timer and the results arrive in a later batch.</ComingSoon>
    </>
  );
}

export function Trends() {
  return (
    <>
      <PageHeader
        title="Trends over time"
        purpose="How the number of alerts and the proof folders change from one check to the next."
      />
      <ComingSoon>The trend charts arrive in a later batch.</ComingSoon>
    </>
  );
}

export function Settings() {
  return (
    <>
      <PageHeader
        title="Settings & changes"
        purpose="The settings AEGIS uses, how to ask for a change, and the list of past changes."
      />
      <ComingSoon>Active settings, change requests and the change log arrive in a later batch.</ComingSoon>
    </>
  );
}

export function NotFound() {
  return (
    <>
      <PageHeader title="Page not found" purpose="This page does not exist. Use the menu on the left to go back to your checks." />
    </>
  );
}
