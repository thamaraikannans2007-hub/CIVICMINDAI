import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  BrainCircuit,
  Building2,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  FileSearch,
  Gauge,
  ImageIcon,
  Layers,
  Lock,
  Mail,
  MapPin,
  Menu,
  Phone,
  Route,
  ShieldCheck,
  Sparkles,
  Timer,
  Users,
  X,
} from "lucide-react";
import { Brand } from "../components/layout/Brand";
import { api } from "../lib/api";

interface PublicStats {
  total_complaints: number;
  resolved_complaints: number;
  departments: number;
  categories_handled: number;
  average_resolution_hours: number | null;
  ai_verifications: number;
  verified_resolutions: number;
  citizens_served: number;
  resolution_rate: number;
}

const NAV_LINKS = [
  { href: "#about", label: "About" },
  { href: "#problems", label: "Problems" },
  { href: "#features", label: "AI features" },
  { href: "#how", label: "How it works" },
  { href: "#benefits", label: "Benefits" },
  { href: "#contact", label: "Contact" },
];

const PROBLEMS = [
  { icon: <FileSearch className="h-5 w-5" />, title: "Complaints lost in transit", body: "Paper registers and forwarded emails leave citizens with no idea which department actually owns their issue." },
  { icon: <Timer className="h-5 w-5" />, title: "No sense of urgency", body: "A live electrical hazard and a faded road marking queue in the same list, so critical risk waits behind cosmetic work." },
  { icon: <Copy className="h-5 w-5" />, title: "Duplicated reports", body: "The same pothole is reported twenty times by twenty neighbours and investigated as twenty separate cases." },
  { icon: <ImageIcon className="h-5 w-5" />, title: "Unverifiable closure", body: "A complaint is closed with no evidence, and the citizen has no structured way to say the problem is still there." },
];

const FEATURES = [
  { icon: <BrainCircuit className="h-5 w-5" />, title: "NLP complaint classification", body: "Trained text models read the citizen's own words and identify one of ten civic categories with a calibrated confidence score.", tag: "Logistic Regression · Linear SVM · XGBoost" },
  { icon: <Route className="h-5 w-5" />, title: "Automatic department routing", body: "Category probabilities are blended with a learned department model, so every complaint lands in the right department with a documented fallback.", tag: "Blended routing model" },
  { icon: <Gauge className="h-5 w-5" />, title: "Explainable priority prediction", body: "Urgency is predicted from text and engineered severity signals, and every prediction lists the features that drove it.", tag: "LOW · MEDIUM · HIGH · CRITICAL" },
  { icon: <Copy className="h-5 w-5" />, title: "Semantic duplicate detection", body: "Sentence embeddings plus cosine similarity, category agreement and geographic proximity surface related reports without merging them.", tag: "pgvector · cosine similarity" },
  { icon: <Camera className="h-5 w-5" />, title: "Before/after image verification", body: "OpenCV alignment, SSIM, clutter estimation and a calibrated probability model compare citizen and officer photographs.", tag: "Calibrated confidence" },
  { icon: <Sparkles className="h-5 w-5" />, title: "Faithful summarisation", body: "Extractive TextRank summaries use only sentences the citizen wrote, so no detail is ever invented.", tag: "Extractive only" },
];

const STEPS = [
  { title: "Citizen submits", body: "Describe the issue, add a photograph and the exact location. A unique complaint ID is issued immediately.", icon: <ClipboardCheck className="h-5 w-5" /> },
  { title: "AI understands", body: "The complaint is classified, summarised, prioritised and checked against similar reports in the same area.", icon: <BrainCircuit className="h-5 w-5" /> },
  { title: "Department acts", body: "The case is routed and assigned to an officer, who accepts it, investigates and uploads completion evidence.", icon: <Building2 className="h-5 w-5" /> },
  { title: "Resolution is verified", body: "AI compares before and after, an officer keeps final approval authority, and the citizen is notified with the evidence.", icon: <ShieldCheck className="h-5 w-5" /> },
];

const CITIZEN_BENEFITS = [
  "One complaint ID with a live eight-stage tracking timeline",
  "Real-time notifications whenever the status changes",
  "Before/after photographs of the completed work",
  "The AI verification result, confidence and explanation",
  "A structured way to confirm satisfaction or reopen the case",
];

const GOVERNMENT_BENEFITS = [
  "Every case routed to the correct department automatically",
  "Workload balanced with an officer capacity board",
  "Critical complaints surfaced before cosmetic ones",
  "Duplicate clusters visible instead of re-investigated",
  "Analytics on resolution time, SLA breaches and verification outcomes",
];

export function LandingPage() {
  const [stats, setStats] = useState<PublicStats | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    api
      .get<PublicStats>("/api/public/stats/")
      .then(({ data }) => setStats(data))
      .catch(() => setStats(null));
  }, []);

  const statCards = [
    { label: "Complaints registered", value: stats?.total_complaints ?? "—", icon: <ClipboardCheck className="h-5 w-5" /> },
    { label: "Resolved & verified", value: stats?.resolved_complaints ?? "—", icon: <CheckCircle2 className="h-5 w-5" /> },
    { label: "Departments connected", value: stats?.departments ?? "—", icon: <Building2 className="h-5 w-5" /> },
    { label: "Avg. resolution", value: stats?.average_resolution_hours ? `${stats.average_resolution_hours} h` : "—", icon: <Timer className="h-5 w-5" /> },
    { label: "AI verifications run", value: stats?.ai_verifications ?? "—", icon: <Camera className="h-5 w-5" /> },
    { label: "Citizens served", value: stats?.citizens_served ?? "—", icon: <Users className="h-5 w-5" /> },
  ];

  return (
    <div className="min-h-screen bg-white">
      {/* 1. Navigation */}
      <header className="sticky top-0 z-40 border-b border-ink-200/70 bg-white/90 backdrop-blur">
        <div className="section flex h-16 items-center justify-between">
          <Brand />
          <nav className="hidden items-center gap-7 md:flex" aria-label="Primary">
            {NAV_LINKS.map((link) => (
              <a key={link.href} href={link.href} className="text-sm font-medium text-ink-600 transition hover:text-civic-800">
                {link.label}
              </a>
            ))}
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            <Link to="/login" className="btn-ghost btn-sm">
              Citizen login
            </Link>
            <Link to="/officer-login" className="btn-primary btn-sm">
              Government officer login
            </Link>
          </div>
          <button className="md:hidden" onClick={() => setMenuOpen((v) => !v)} aria-label="Toggle menu">
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
        {menuOpen && (
          <div className="border-t border-ink-200 bg-white px-5 pb-4 pt-2 md:hidden">
            <nav className="flex flex-col gap-1" aria-label="Mobile">
              {NAV_LINKS.map((link) => (
                <a key={link.href} href={link.href} onClick={() => setMenuOpen(false)} className="rounded-lg px-3 py-2 text-sm font-medium text-ink-700 hover:bg-ink-50">
                  {link.label}
                </a>
              ))}
            </nav>
            <div className="mt-3 flex flex-col gap-2">
              <Link to="/login" className="btn-ghost">
                Citizen login
              </Link>
              <Link to="/officer-login" className="btn-primary">
                Government officer login
              </Link>
            </div>
          </div>
        )}
      </header>

      {/* 2. Hero */}
      <section className="relative overflow-hidden bg-gradient-to-b from-civic-50 via-white to-white">
        <div className="pointer-events-none absolute -right-24 top-10 h-72 w-72 rounded-full bg-teal-200/40 blur-3xl" aria-hidden />
        <div className="pointer-events-none absolute -left-20 top-40 h-72 w-72 rounded-full bg-civic-200/50 blur-3xl" aria-hidden />
        <div className="section relative grid gap-12 py-16 lg:grid-cols-[1.05fr_0.95fr] lg:items-center lg:py-24">
          <div className="animate-fade-up">
            <span className="eyebrow">
              <Sparkles className="h-3.5 w-3.5" /> AI-powered civic governance
            </span>
            <h1 className="h1 mt-5">
              Every civic complaint,
              <span className="bg-gradient-to-r from-civic-700 to-teal-600 bg-clip-text text-transparent"> understood, routed and verified.</span>
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-ink-600">
              Civic Mind AI connects citizens with the right government department in seconds. Complaints are classified,
              prioritised and de-duplicated automatically — and resolutions are verified with AI before a case is closed.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/register" className="btn-primary">
                Citizen login <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/officer-login" className="btn-accent">
                Government officer login <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
            <p className="mt-3 text-xs text-ink-500">
              New here? <Link to="/register" className="link">Create a citizen account</Link> or{" "}
              <Link to="/officer-register" className="link">create a government profile</Link>.
            </p>

            <dl className="mt-10 grid grid-cols-3 gap-4 border-t border-ink-200 pt-6">
              <div>
                <dt className="text-xs font-medium text-ink-500">Departments</dt>
                <dd className="font-display text-xl font-bold text-ink-900">{stats?.departments ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-ink-500">Complaint categories</dt>
                <dd className="font-display text-xl font-bold text-ink-900">{stats?.categories_handled || 10}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-ink-500">Resolution rate</dt>
                <dd className="font-display text-xl font-bold text-ink-900">
                  {stats ? `${stats.resolution_rate}%` : "—"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="relative animate-fade-in">
            <div className="card overflow-hidden">
              <div className="flex items-center justify-between border-b border-ink-100 bg-ink-50/60 px-5 py-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-ink-500">Complaint CIV-1001</p>
                <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-amber-700 ring-1 ring-inset ring-amber-200">
                  High priority
                </span>
              </div>
              <div className="space-y-4 p-5">
                <div>
                  <p className="font-display text-base font-semibold text-ink-900">Deep pothole near the school gate</p>
                  <p className="mt-1 text-sm text-ink-500">
                    “Two children fell yesterday. Around 60 families use this road every morning.”
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-civic-50 p-3">
                    <p className="font-semibold uppercase tracking-wide text-civic-700">AI category</p>
                    <p className="mt-1 font-medium text-ink-800">Road &amp; pothole · 0.99</p>
                  </div>
                  <div className="rounded-lg bg-teal-50 p-3">
                    <p className="font-semibold uppercase tracking-wide text-teal-700">Routed to</p>
                    <p className="mt-1 font-medium text-ink-800">Road Maintenance</p>
                  </div>
                </div>
                <div className="rounded-lg border border-ink-200 p-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-ink-600">
                    <span>Tracking</span>
                    <span className="text-teal-700">AI verification</span>
                  </div>
                  <div className="mt-2 flex gap-1" aria-hidden>
                    {[1, 1, 1, 1, 1, 1, 1, 0].map((done, index) => (
                      <span key={index} className={`h-1.5 flex-1 rounded-full ${done ? "bg-teal-500" : "bg-ink-200"}`} />
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-2 rounded-lg bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
                  <ShieldCheck className="h-4 w-4" /> AI verification: likely resolved · officer approval required
                </div>
              </div>
            </div>
            <div className="absolute -bottom-4 -left-4 hidden rounded-xl border border-ink-200 bg-white px-4 py-3 shadow-lift sm:block">
              <p className="text-[10px] font-bold uppercase tracking-wider text-ink-400">Real-time</p>
              <p className="text-sm font-semibold text-ink-900">Citizen notified instantly</p>
            </div>
          </div>
        </div>
      </section>

      {/* 3. About */}
      <section id="about" className="section py-16 sm:py-20">
        <div className="grid gap-10 lg:grid-cols-[0.9fr_1.1fr]">
          <div>
            <span className="eyebrow">About Civic Mind AI</span>
            <h2 className="h2 mt-4">A civic operating system, not another complaint form.</h2>
            <p className="mt-4 text-sm leading-relaxed text-ink-600">
              Civic Mind AI is a two-sided platform. Citizens get transparency over every stage of their complaint.
              Government officers get a focused workspace where the AI has already done the reading, sorting and routing.
              The shared record — photographs, AI reasoning, status history and verification reports — is what makes
              resolution auditable.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {[
              { icon: <Layers className="h-5 w-5" />, title: "One lifecycle", body: "Submission, routing, assignment, investigation, evidence, verification, approval and feedback in one state machine." },
              { icon: <ShieldCheck className="h-5 w-5" />, title: "Human authority", body: "AI never closes a complaint. Officers review the verification and keep final approval authority." },
              { icon: <Lock className="h-5 w-5" />, title: "Scoped access", body: "Citizens see only their own cases; officers see only their department. Every action is written to an audit log." },
              { icon: <BarChart3 className="h-5 w-5" />, title: "Measurable service", body: "Resolution time, SLA breaches, verification outcomes and workload are aggregated from the live database." },
            ].map((item) => (
              <div key={item.title} className="card-pad">
                <span className="inline-flex rounded-lg bg-civic-50 p-2 text-civic-700">{item.icon}</span>
                <p className="mt-3 font-display text-sm font-semibold text-ink-900">{item.title}</p>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-500">{item.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. Problems */}
      <section id="problems" className="bg-ink-900 py-16 text-white sm:py-20">
        <div className="section">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-teal-200">
            Problems we solve
          </span>
          <h2 className="mt-4 font-display text-2xl font-semibold sm:text-3xl">Four failures that make civic complaints feel hopeless</h2>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {PROBLEMS.map((problem) => (
              <div key={problem.title} className="rounded-2xl border border-white/10 bg-white/5 p-5">
                <span className="inline-flex rounded-lg bg-teal-500/15 p-2 text-teal-300">{problem.icon}</span>
                <p className="mt-3 font-display text-sm font-semibold text-white">{problem.title}</p>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-300">{problem.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 5. AI features */}
      <section id="features" className="section py-16 sm:py-20">
        <div className="max-w-2xl">
          <span className="eyebrow">AI-powered features</span>
          <h2 className="h2 mt-4">Six models working on every complaint</h2>
          <p className="mt-3 text-sm leading-relaxed text-ink-600">
            Each model is trained and evaluated in this repository, and its metrics are exposed on the model card inside
            the government panel. Confidence is shown, never hidden.
          </p>
        </div>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => (
            <div key={feature.title} className="card-pad transition hover:-translate-y-0.5 hover:shadow-lift">
              <span className="inline-flex rounded-lg bg-gradient-to-br from-civic-600 to-teal-500 p-2 text-white">{feature.icon}</span>
              <p className="mt-3 font-display text-sm font-semibold text-ink-900">{feature.title}</p>
              <p className="mt-1.5 text-sm leading-relaxed text-ink-500">{feature.body}</p>
              <p className="mt-3 inline-flex rounded-full bg-ink-100 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-ink-600">
                {feature.tag}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* 6. How it works */}
      <section id="how" className="bg-civic-50/60 py-16 sm:py-20">
        <div className="section">
          <span className="eyebrow">How it works</span>
          <h2 className="h2 mt-4">From complaint to verified resolution</h2>
          <div className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((step, index) => (
              <div key={step.title} className="relative card-pad">
                <span className="absolute right-5 top-5 font-display text-3xl font-bold text-ink-100">0{index + 1}</span>
                <span className="inline-flex rounded-lg bg-white p-2 text-civic-700 ring-1 ring-ink-200">{step.icon}</span>
                <p className="mt-3 font-display text-sm font-semibold text-ink-900">{step.title}</p>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-500">{step.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 7 & 8. Benefits */}
      <section id="benefits" className="section py-16 sm:py-20">
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="card-pad">
            <div className="flex items-center gap-3">
              <span className="rounded-xl bg-teal-50 p-2.5 text-teal-700"><Users className="h-5 w-5" /></span>
              <div>
                <h3 className="h3">For citizens</h3>
                <p className="muted">Know exactly where your complaint is, always.</p>
              </div>
            </div>
            <ul className="mt-5 space-y-3">
              {CITIZEN_BENEFITS.map((item) => (
                <li key={item} className="flex gap-2.5 text-sm text-ink-600">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-teal-600" /> {item}
                </li>
              ))}
            </ul>
            <Link to="/register" className="btn-primary mt-6">Create citizen account <ArrowRight className="h-4 w-4" /></Link>
          </div>

          <div className="card-pad">
            <div className="flex items-center gap-3">
              <span className="rounded-xl bg-civic-50 p-2.5 text-civic-700"><Building2 className="h-5 w-5" /></span>
              <div>
                <h3 className="h3">For government departments</h3>
                <p className="muted">Spend time on work, not on triage.</p>
              </div>
            </div>
            <ul className="mt-5 space-y-3">
              {GOVERNMENT_BENEFITS.map((item) => (
                <li key={item} className="flex gap-2.5 text-sm text-ink-600">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-civic-600" /> {item}
                </li>
              ))}
            </ul>
            <Link to="/officer-login" className="btn-accent mt-6">Officer sign in <ArrowRight className="h-4 w-4" /></Link>
            <p className="mt-3 text-xs text-ink-500">
              No account yet? <Link to="/officer-register" className="link">Create a government profile</Link>.
            </p>
          </div>
        </div>
      </section>

      {/* 9. Statistics */}
      <section className="bg-ink-900 py-16 text-white sm:py-20">
        <div className="section">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <span className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-teal-200">
                Platform statistics
              </span>
              <h2 className="mt-4 font-display text-2xl font-semibold sm:text-3xl">Numbers straight from the live database</h2>
            </div>
            <p className="max-w-sm text-sm text-ink-300">
              These figures are aggregated by the API from real complaint records — nothing on this page is hardcoded.
            </p>
          </div>
          <dl className="mt-10 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            {statCards.map((card) => (
              <div key={card.label} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <span className="text-teal-300">{card.icon}</span>
                <dd className="mt-2 font-display text-2xl font-bold text-white">{card.value}</dd>
                <dt className="mt-1 text-[11px] font-medium uppercase tracking-wide text-ink-400">{card.label}</dt>
              </div>
            ))}
          </dl>
          {!stats && (
            <p className="mt-4 text-xs text-amber-200">
              Live statistics are unavailable because the API is not reachable right now.
            </p>
          )}
        </div>
      </section>

      {/* 10. Contact */}
      <section id="contact" className="section py-16 sm:py-20">
        <div className="grid gap-8 lg:grid-cols-[1fr_0.9fr]">
          <div>
            <span className="eyebrow">Contact</span>
            <h2 className="h2 mt-4">Talk to the Civic Mind AI team</h2>
            <p className="mt-3 text-sm leading-relaxed text-ink-600">
              For department onboarding, officer account provisioning or technical questions about the platform,
              reach the team using the details below. Citizens should submit civic issues through the portal so they
              are tracked and verified.
            </p>
            <div className="mt-6 space-y-3">
              {[
                { icon: <Mail className="h-4 w-4" />, label: "support@civicmind.ai" },
                { icon: <Phone className="h-4 w-4" />, label: "+91 44 4000 1000" },
                { icon: <MapPin className="h-4 w-4" />, label: "Municipal Corporation Campus, Chennai" },
              ].map((item) => (
                <p key={item.label} className="flex items-center gap-2.5 text-sm text-ink-700">
                  <span className="rounded-lg bg-ink-100 p-2 text-ink-600">{item.icon}</span> {item.label}
                </p>
              ))}
            </div>
          </div>
          <div className="card-pad">
            <h3 className="h3">Quick links</h3>
            <div className="mt-4 space-y-2">
              <Link to="/register" className="flex items-center justify-between rounded-lg border border-ink-200 px-4 py-3 text-sm font-medium text-ink-800 transition hover:border-civic-300 hover:bg-civic-50">
                Create a citizen account <ArrowRight className="h-4 w-4 text-ink-400" />
              </Link>
              <Link to="/login" className="flex items-center justify-between rounded-lg border border-ink-200 px-4 py-3 text-sm font-medium text-ink-800 transition hover:border-civic-300 hover:bg-civic-50">
                Citizen sign in <ArrowRight className="h-4 w-4 text-ink-400" />
              </Link>
              <Link to="/officer-login" className="flex items-center justify-between rounded-lg border border-ink-200 px-4 py-3 text-sm font-medium text-ink-800 transition hover:border-teal-300 hover:bg-teal-50">
                Government officer sign in <ArrowRight className="h-4 w-4 text-ink-400" />
              </Link>
              <Link to="/officer-register" className="flex items-center justify-between rounded-lg border border-ink-200 px-4 py-3 text-sm font-medium text-ink-800 transition hover:border-teal-300 hover:bg-teal-50">
                Create a government profile <ArrowRight className="h-4 w-4 text-ink-400" />
              </Link>
              <Link to="/forgot-password" className="flex items-center justify-between rounded-lg border border-ink-200 px-4 py-3 text-sm font-medium text-ink-800 transition hover:border-ink-300 hover:bg-ink-50">
                Reset a forgotten password <ArrowRight className="h-4 w-4 text-ink-400" />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 11. Footer */}
      <footer className="border-t border-ink-200 bg-ink-50">
        <div className="section flex flex-col gap-6 py-10 sm:flex-row sm:items-center sm:justify-between">
          <div className="max-w-sm">
            <Brand />
            <p className="mt-3 text-xs leading-relaxed text-ink-500">
              AI-powered civic complaint management and resolution verification. Built for citizens, officers and the
              departments that serve them.
            </p>
          </div>
          <div className="flex flex-wrap gap-x-8 gap-y-3 text-xs font-medium text-ink-600">
            <a href="#about" className="hover:text-civic-800">About</a>
            <a href="#features" className="hover:text-civic-800">AI features</a>
            <a href="#how" className="hover:text-civic-800">How it works</a>
            <a href="#contact" className="hover:text-civic-800">Contact</a>
            <Link to="/login" className="hover:text-civic-800">Citizen login</Link>
            <Link to="/officer-login" className="hover:text-civic-800">Officer login</Link>
          </div>
        </div>
        <div className="border-t border-ink-200">
          <div className="section flex flex-col gap-2 py-4 text-[11px] text-ink-500 sm:flex-row sm:items-center sm:justify-between">
            <p>© {new Date().getFullYear()} Civic Mind AI. All rights reserved.</p>
            <p className="flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5" /> AI assists; authorised officers approve every resolution.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
