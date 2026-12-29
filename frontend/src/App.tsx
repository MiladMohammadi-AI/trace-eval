import { lazy, Suspense, useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { saveToken } from "./api";
import { Logo, Page, State } from "./ui";

const Overview = lazy(() => import("./pages/Overview"));
const Traces = lazy(() => import("./pages/Traces"));
const TraceDetail = lazy(() => import("./pages/TraceDetail"));
const Runs = lazy(() => import("./pages/Runs"));
const RunDetail = lazy(() => import("./pages/RunDetail"));
const Compare = lazy(() => import("./pages/Compare"));
const Regressions = lazy(() => import("./pages/Regressions"));
const Gates = lazy(() => import("./pages/Gates"));
const Datasets = lazy(() => import("./pages/Datasets"));
const Annotate = lazy(() => import("./pages/Annotate"));
const Calibration = lazy(() => import("./pages/Calibration"));
const Resources = lazy(() => import("./pages/Resources"));
const Health = lazy(() => import("./pages/Health"));

const NAV = [
  ["Observe", [["/", "Overview"], ["/traces", "Traces"], ["/resources", "Cost and resources"]]],
  ["Evaluate", [["/runs", "Evaluation runs"], ["/datasets", "Golden datasets"], ["/annotate", "Human evaluation"], ["/calibration", "Judge calibration"]]],
  ["Decide", [["/compare", "Compare versions"], ["/regressions", "Regressions"], ["/gates", "Quality gates"]]],
  ["System", [["/health", "Health"]]],
] as const;

export default function App() {
  const [open, setOpen] = useState(false);
  const [locked, setLocked] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    const lock = () => setLocked(true);
    window.addEventListener("traceeval-unauthorized", lock);
    return () => window.removeEventListener("traceeval-unauthorized", lock);
  }, []);
  if (locked) return <Unlock />;
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_minmax(0,1fr)]">
      <aside className="border-line bg-panel/60 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto lg:border-r">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <NavLink to="/" className="flex items-center gap-2.5 text-lg font-semibold tracking-tight"><Logo />TraceEval</NavLink>
          <button className="btn-quiet lg:hidden" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>Menu</button>
        </div>
        <nav id="nav" aria-label="Main" className={`${open ? "block" : "hidden"} px-3 py-4 lg:block`}>
          {NAV.map(([group, links]) => (
            <div key={group} className="mb-5">
              <p className="px-2 pb-1 text-xs text-muted">{group}</p>
              {links.map(([to, name]) => (
                <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `block rounded-md px-2 py-1.5 ${isActive ? "bg-raised font-medium text-text" : "text-muted hover:text-text"}`}>{name}</NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <Suspense fallback={<main className="p-8"><State loading /></main>}>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/traces" element={<Traces />} />
          <Route path="/traces/:id" element={<TraceDetail />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/:id" element={<RunDetail />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/regressions" element={<Regressions />} />
          <Route path="/gates" element={<Gates />} />
          <Route path="/datasets" element={<Datasets />} />
          <Route path="/annotate" element={<Annotate />} />
          <Route path="/calibration" element={<Calibration />} />
          <Route path="/resources" element={<Resources />} />
          <Route path="/health" element={<Health />} />
          <Route path="*" element={<Page title="Page not found"><NavLink to="/" className="text-cyan">Go to the overview</NavLink></Page>} />
        </Routes>
      </Suspense>
    </div>
  );
}

function Unlock() {
  const [token, setToken] = useState("");
  return (
    <main className="grid min-h-screen place-items-center p-6">
      <form className="panel w-full max-w-sm space-y-4 p-6" onSubmit={(e) => { e.preventDefault(); saveToken(token); window.location.reload(); }}>
        <Logo size={36} />
        <h1>Enter access token</h1>
        <p className="text-muted">Use the value of TRACEEVAL_API_TOKEN from the server. It is kept until you close this tab.</p>
        <label className="block"><span className="mb-1 block text-muted">Token</span><input className="field" type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} required /></label>
        <button className="btn">Continue</button>
      </form>
    </main>
  );
}
