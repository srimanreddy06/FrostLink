import React from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeftRight,
  ArrowRight,
  BrainCircuit,
  Building2,
  Camera,
  CheckCircle2,
  ChevronDown,
  ClockAlert,
  GitCompareArrows,
  HandHeart,
  HeartHandshake,
  Moon,
  QrCode,
  ShieldCheck,
  Snowflake,
  Sun,
  Truck,
  Users,
} from 'lucide-react'
import { motion } from 'framer-motion'
import { api } from '@/services/api'
import { useTheme } from '@/context/ThemeContext'
import { ColdWaveSimulator } from '@/components/ColdWaveSimulator'
import { FrostLinkLogo } from '@/components/UI'
import { ReliefMap } from '@/components/ReliefMap'

const CORE_MODULES = [
  {
    icon: <Camera className="h-5 w-5 text-[#38BDF8]" />,
    title: 'Smart Donation Hub',
    desc: 'Upload donation photos with Amazon Rekognition category suggestions, condition grading, and end-to-end status tracking.',
  },
  {
    icon: <BrainCircuit className="h-5 w-5 text-[#14B8A6]" />,
    title: 'WarmthOS Need Detection',
    desc: 'Weather-aware urgency scoring (0–100) combining temperature, shortage, vulnerability, wait time, and population scale.',
  },
  {
    icon: <GitCompareArrows className="h-5 w-5 text-[#38BDF8]" />,
    title: 'Intelligent Matching Engine',
    desc: 'Deterministic, atomic allocation with partial fulfillment, FEFO ordering, and human approval before dispatch.',
  },
  {
    icon: <ArrowLeftRight className="h-5 w-5 text-[#F59E0B]" />,
    title: 'NGO-to-NGO Resource Exchange',
    desc: 'Automatically detects surplus above safety stock and coordinates verified inter-organisation transfers.',
  },
  {
    icon: <QrCode className="h-5 w-5 text-[#14B8A6]" />,
    title: 'QR-Based Delivery Tracking',
    desc: 'Expiring HMAC-signed QR verification prevents duplicate confirmations while preserving beneficiary privacy.',
  },
  {
    icon: <ClockAlert className="h-5 w-5 text-[#F59E0B]" />,
    title: 'Expiry & Waste Prevention',
    desc: 'Scheduled expiry countdowns, automatic quarantine of expired stock, and First-Expiry-First-Out dispatch.',
  },
]

const FAQS = [
  {
    q: 'How does FrostLink prevent AI from making unauthorized aid decisions?',
    a: 'WarmthOS computes transparent, weighted urgency scores and Amazon Bedrock summarizes field notes, but verified human NGO administrators must approve every allocation, transfer, or score override.',
  },
  {
    q: 'How are vulnerable beneficiaries’ locations protected?',
    a: 'The public and partner relief map displays verified NGO warehouses, community shelters, and aggregated area zones—never individual street addresses or personal identifiers.',
  },
  {
    q: 'How does safety stock work in NGO-to-NGO transfers?',
    a: 'AidSync enforces each organisation’s configured safety stock threshold at both recommendation and database reservation time, preventing transfers that would deplete local emergency reserves.',
  },
  {
    q: 'Can donors confirm their items arrived without seeing beneficiary data?',
    a: 'Yes. Donors see anonymized milestone confirmations and QR-verified delivery timestamps without accessing beneficiary names, photos, or private shelter details.',
  },
]

export const LandingPage: React.FC = () => {
  const { dark, toggleTheme } = useTheme()

  const { data: overview } = useQuery({
    queryKey: ['public-overview'],
    queryFn: api.getAnalyticsOverview,
  })

  const { data: riskAreas } = useQuery({
    queryKey: ['public-risk-areas'],
    queryFn: api.getRiskAreas,
  })

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#0F172A] dark:bg-[#090E1A] dark:text-slate-100">
      {/* Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
          <FrostLinkLogo />
          <nav className="hidden items-center gap-7 text-sm font-medium text-slate-600 md:flex dark:text-slate-300">
            <a href="#how-it-works" className="hover:text-[#0F172A] dark:hover:text-white">How It Works</a>
            <a href="#simulator" className="hover:text-[#0F172A] dark:hover:text-white">Allocation Engine</a>
            <a href="#map" className="hover:text-[#0F172A] dark:hover:text-white">Relief Map</a>
            <a href="#modules" className="hover:text-[#0F172A] dark:hover:text-white">Modules</a>
            <a href="#faq" className="hover:text-[#0F172A] dark:hover:text-white">FAQ</a>
          </nav>
          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link
              to="/auth"
              className="rounded-xl border border-slate-200 px-3.5 py-2 text-sm font-semibold text-[#0F172A] hover:bg-slate-100 dark:border-slate-700 dark:text-white dark:hover:bg-slate-800"
            >
              Sign In
            </Link>
            <Link
              to="/auth?mode=register&role=donor"
              className="hidden rounded-xl bg-[#0F172A] px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 sm:inline-flex dark:bg-[#38BDF8] dark:text-[#0F172A]"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-slate-200/70 bg-gradient-to-b from-sky-50/70 via-[#F8FAFC] to-[#F8FAFC] py-16 sm:py-24 dark:border-slate-800 dark:from-[#0F172A] dark:via-[#090E1A] dark:to-[#090E1A]">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:px-8">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-7"
          >
            <span className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-white px-3.5 py-1 text-xs font-semibold text-sky-700 shadow-sm dark:border-sky-800 dark:bg-slate-900 dark:text-[#38BDF8]">
              <Snowflake className="h-3.5 w-3.5" />
              WarmthOS + AidSync · AWS-Powered Humanitarian Logistics
            </span>
            <h1 className="mt-5 font-display text-4xl font-extrabold tracking-tight text-[#0F172A] sm:text-5xl lg:text-6xl dark:text-white">
              Every donation finds its way to someone who needs it.
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
              FrostLink is a weather-aware humanitarian resource allocation network that detects cold-wave
              emergencies early, redistributes surplus NGO inventory before shortages escalate, and
              verifies last-mile winter relief with tamper-proof QR tracking.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3.5">
              <Link
                to="/auth?mode=register&role=donor"
                className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A] dark:hover:bg-sky-300"
              >
                <HeartHandshake className="h-4 w-4" />
                Donate Now
              </Link>
              <Link
                to="/auth?mode=register&role=beneficiary"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-sm font-semibold text-[#0F172A] transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:hover:bg-slate-800"
              >
                <HandHeart className="h-4 w-4 text-[#14B8A6]" />
                Request Help
              </Link>
              <Link
                to="/auth"
                className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold text-[#0284C7] hover:underline dark:text-[#38BDF8]"
              >
                Explore Live Demo
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </motion.div>

          {/* Hero Visual Card */}
          <div className="lg:col-span-5">
            <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-card dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4 dark:border-slate-800">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Live Winter Relief Pulse
                  </p>
                  <p className="font-display text-lg font-bold">Area A Cold-Wave Response</p>
                </div>
                <span className="rounded-full bg-rose-100 px-2.5 py-1 text-xs font-bold text-rose-700 dark:bg-rose-950 dark:text-rose-300">
                  -5.4°C Alert
                </span>
              </div>
              <div className="mt-4 space-y-3">
                <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/70">
                  <div className="flex justify-between text-xs font-semibold">
                    <span>WarmthOS Urgency Score</span>
                    <span className="text-rose-600 dark:text-rose-400">Area A · Critical/High</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    400 displaced people · 80 blankets on hand · 320 deficit detected
                  </p>
                </div>
                <div className="rounded-xl bg-sky-50/70 p-3.5 dark:bg-sky-950/30">
                  <div className="flex justify-between text-xs font-semibold text-sky-900 dark:text-sky-200">
                    <span>AidSync Surplus Detection</span>
                    <span className="text-teal-600 dark:text-teal-400">Area C Hub</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                    150 blankets available above 250-unit safety stock → ready for transfer
                  </p>
                </div>
                <div className="flex items-center justify-between rounded-xl border border-teal-200 bg-teal-50/60 px-3.5 py-2.5 text-xs font-semibold text-teal-800 dark:border-teal-900 dark:bg-teal-950/30 dark:text-teal-300">
                  <span className="flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4" />
                    QR-Verified Last-Mile Chain
                  </span>
                  <span>Zero Replay Risk</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Impact Metrics */}
      <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {[
            { label: 'People Supported (Verified)', value: overview?.people_supported ?? 412 },
            { label: 'Active Relief NGOs', value: overview?.active_ngos ?? 3 },
            { label: 'Donations Tracked', value: overview?.total_donations ?? 2 },
            { label: 'Verified Deliveries', value: overview?.deliveries_completed ?? 1 },
          ].map((stat) => (
            <div
              key={stat.label}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 text-center shadow-soft dark:border-slate-800 dark:bg-slate-900"
            >
              <p className="font-display text-3xl font-extrabold text-[#0F172A] dark:text-[#38BDF8]">
                {stat.value}
              </p>
              <p className="mt-1 text-xs font-medium text-slate-500 dark:text-slate-400">
                {stat.label}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* How FrostLink Works */}
      <section id="how-it-works" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="text-center">
          <h2 className="font-display text-3xl font-bold">How FrostLink Works</h2>
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
            Coordinating winter relief from weather intelligence to verified doorstep delivery.
          </p>
        </div>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {[
            {
              step: '01',
              title: 'Detect Cold-Wave Urgency',
              desc: 'WarmthOS ingests Open-Meteo temperatures and shelter reports to rank verified needs on a transparent 0–100 urgency scale.',
            },
            {
              step: '02',
              title: 'Match & Redistribute Stock',
              desc: 'AidSync pairs shortages with nearby inventory and surplus NGO hubs—enforcing safety stock, FEFO expiry, and human approval.',
            },
            {
              step: '03',
              title: 'QR-Verified Last Mile',
              desc: 'Volunteers accept routes and confirm handovers using single-use expiring QR tokens while donors see privacy-safe proof.',
            },
          ].map((item) => (
            <div
              key={item.step}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card dark:border-slate-800 dark:bg-slate-900"
            >
              <span className="font-display text-xs font-bold uppercase tracking-widest text-[#0284C7] dark:text-[#38BDF8]">
                Step {item.step}
              </span>
              <h3 className="mt-2 font-display text-lg font-bold">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                {item.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Interactive Cold-Wave Allocation Simulator */}
      <section id="simulator" className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <ColdWaveSimulator />
      </section>

      {/* Interactive Relief Map */}
      <section id="map" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-display text-3xl font-bold">Live Humanitarian Relief Map</h2>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              Verified NGOs, shelter capacities, cold-wave risk levels, and regional inventory balance.
            </p>
          </div>
          <Link
            to="/auth"
            className="text-sm font-semibold text-[#0284C7] hover:underline dark:text-[#38BDF8]"
          >
            Open Operator Map →
          </Link>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900">
          <ReliefMap markers={riskAreas?.markers || []} height="400px" />
        </div>
      </section>

      {/* Six Core Modules */}
      <section id="modules" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="text-center">
          <h2 className="font-display text-3xl font-bold">Six Intelligent Relief Modules</h2>
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
            Built for accountability, zero inventory conflicts, and transparent humanitarian operations.
          </p>
        </div>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {CORE_MODULES.map((m) => (
            <div
              key={m.title}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-soft transition hover:-translate-y-0.5 hover:shadow-card dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 dark:bg-slate-800">
                {m.icon}
              </div>
              <h3 className="mt-4 font-display text-base font-bold">{m.title}</h3>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{m.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* NGO Partnership & Volunteer Registration */}
      <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-[#0F172A] p-8 text-white shadow-card">
            <Building2 className="h-8 w-8 text-[#38BDF8]" />
            <h3 className="mt-4 font-display text-2xl font-bold">NGO & Shelter Partnership</h3>
            <p className="mt-2 text-sm text-slate-300">
              Coordinate regional cold-wave reserves, receive surplus inter-NGO transfers, and manage verified winter inventories with zero spreadsheets.
            </p>
            <Link
              to="/auth?mode=register&role=ngo"
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-[#38BDF8] px-5 py-2.5 text-sm font-semibold text-[#0F172A] hover:bg-sky-300"
            >
              Join as Partner NGO
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-card dark:border-slate-800 dark:bg-slate-900">
            <Truck className="h-8 w-8 text-[#14B8A6]" />
            <h3 className="mt-4 font-display text-2xl font-bold">Volunteer Last-Mile Fleet</h3>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
              Accept verified winter dispatch routes, navigate pickup-to-shelter corridors, and confirm safe delivery with instant QR verification.
            </p>
            <Link
              to="/auth?mode=register&role=volunteer"
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-[#14B8A6] px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-600"
            >
              <Users className="h-4 w-4" />
              Register as Volunteer
            </Link>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-4xl px-4 py-14 sm:px-6 lg:px-8">
        <h2 className="text-center font-display text-3xl font-bold">Frequently Asked Questions</h2>
        <div className="mt-8 space-y-3">
          {FAQS.map((item) => (
            <details
              key={item.q}
              className="group rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <summary className="flex cursor-pointer list-none items-center justify-between font-display text-sm font-bold">
                <span>{item.q}</span>
                <ChevronDown className="h-4 w-4 text-slate-400 transition group-open:rotate-180" />
              </summary>
              <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                {item.a}
              </p>
            </details>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white py-10 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 sm:flex-row sm:px-6 lg:px-8">
          <FrostLinkLogo />
          <p className="text-center text-xs text-slate-500 dark:text-slate-400">
            FrostLink · WarmthOS & AidSync · Every donation finds its way to someone who needs it.
          </p>
          <div className="flex items-center gap-4 text-xs font-medium text-slate-500">
            <Link to="/auth" className="hover:text-[#0F172A] dark:hover:text-white">Sign In</Link>
            <a href="#simulator" className="hover:text-[#0F172A] dark:hover:text-white">Demo Scenario</a>
          </div>
        </div>
      </footer>
    </div>
  )
}
