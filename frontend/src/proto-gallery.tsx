import React, { useState } from 'react'
import ReactDOM from 'react-dom/client'
import { MotionConfig } from 'motion/react'
import { initTheme } from '@primnox/ui'
import './styles/fonts.css'
import './styles/fluent-fonts.css'
import './styles/tailwind.css'
import './styles/themes.css'
import './styles/progressive-disclosure.css'

import { MainstreamShowcase } from './components/proto/mainstream-assistants'
import CodingAgentsDemoPage from './components/proto/coding-agents/Demo'
import { ResearchPanel } from './components/proto/research-build-agents'
import { ResponsePrimitivesDemo } from './components/proto/response-primitives'
import { ArtifactCardsShowcase } from './components/proto/artifact-cards'
import { ArtifactModelDemo } from './components/proto/artifact-model'
import { AgentStatusDemo } from './components/proto/agent-status'
import { ProgressiveDisclosureShowcase } from './components/examples/ProgressiveDisclosureExamples'
import { StoryGallery } from './components/RecoveryBlock.stories'
import { ComposerDemo } from './components/proto/navigation-composer'
import FamiliarityDesignProto from './components/proto/familiarity-design'
import { LongRunningAgentsDemo } from './components/proto/long-running-agents/Demo'
import { BenchmarkRoadmapDemo } from './components/proto/benchmark-roadmap'
import { FluentFoundationDemo } from './components/proto/fluent-foundation/Demo'
import { StudyPipelineDemo } from './components/proto/study-pipeline/Demo'
import { StudyView } from './app/views/StudyView'
import { PrimnoxFluentProvider } from '@primnox/ui'

// The thirteen research units each built a prototype in isolation, on its own
// port, against its own mock data. That was right for producing them and wrong
// for judging them: nobody compares two interfaces by running two dev servers.
// This gallery is the comparison surface — one server, one theme, one place to
// see whether the units actually agree with each other.
//
// All thirteen units are represented. Units 4 and 13 arrived late: the first
// attempt at 4 produced a backend classifier instead of the response-primitive
// rule, and 13 benchmarked productivity suites instead of AI products. Both
// were re-run against the actual brief.

interface Proto {
  id: string
  unit: number
  title: string
  blurb: string
  render: () => React.ReactNode
}

const PROTOS: Proto[] = [
  {
    id: 'mainstream-assistants',
    unit: 1,
    title: 'Mainstream assistants',
    // Not "copy and search are missing" — unit 13 found both already shipped
    // (TurnBlock.tsx:138, App.tsx:479). What is missing is narrower.
    blurb: 'Regenerate, suggested prompts, and a copy button no touch user can reach.',
    render: () => <MainstreamShowcase />,
  },
  {
    id: 'coding-agents',
    unit: 2,
    title: 'Coding agents',
    blurb: 'Diff viewer, file-tree markers, and an approval gate before changes apply.',
    render: () => <CodingAgentsDemoPage />,
  },
  {
    id: 'research-build-agents',
    unit: 3,
    title: 'Research agents',
    blurb: 'Claim → evidence: the provenance world_model.py records but the UI never shows.',
    // embedded, because embedded={false} renders fixed inset-0 and covers the
    // gallery's own navigation.
    render: () => <ResearchPanel embedded />,
  },
  {
    id: 'response-primitives',
    unit: 4,
    title: 'Response primitives',
    blurb: 'One rule places any payload at inline / block / panel — semantic type is not an input.',
    render: () => <ResponsePrimitivesDemo />,
  },
  {
    id: 'artifact-cards',
    unit: 5,
    title: 'Artifact cards',
    blurb: 'Progressive action disclosure across execution, code, error and table cards.',
    render: () => <ArtifactCardsShowcase />,
  },
  {
    id: 'artifact-model',
    unit: 6,
    title: 'Artifact model',
    blurb: 'Three types through one metadata shape — and where the shared lifecycle breaks.',
    render: () => <ArtifactModelDemo />,
  },
  {
    id: 'agent-status',
    unit: 7,
    title: 'Agent status',
    blurb: 'Glance / expanded / deep-inspect, with duration deciding which level opens.',
    render: () => <AgentStatusDemo />,
  },
  {
    id: 'progressive-disclosure',
    unit: 8,
    title: 'Progressive disclosure',
    blurb: 'The five-level model applied to messages, settings, permissions and errors.',
    render: () => <ProgressiveDisclosureShowcase />,
  },
  {
    id: 'failure-recovery',
    unit: 9,
    title: 'Failure & recovery',
    blurb: 'Ten failure kinds, each offering only the recovery that can actually work.',
    render: () => <StoryGallery />,
  },
  {
    id: 'long-running-agents',
    unit: 10,
    title: 'Long-running agents',
    blurb: 'Delegate, leave, come back — indicator, task panel and catch-up summary.',
    render: () => <LongRunningAgentsDemo />,
  },
  {
    id: 'navigation-composer',
    unit: 11,
    title: 'Navigation & composer',
    blurb: 'The rail, the conversation list and the composer, extracted from App.tsx.',
    render: () => <ComposerDemo />,
  },
  {
    id: 'familiarity-design',
    unit: 12,
    title: 'Familiarity & design',
    blurb: 'The same components dark and light — the one DESIGN.md verdict that changed.',
    render: () => <FamiliarityDesignProto />,
  },
  {
    id: 'benchmark-roadmap',
    unit: 13,
    title: 'Benchmark & roadmap',
    blurb: '26 unverified cells, six rows where mainstream wins, and what to build first.',
    render: () => <BenchmarkRoadmapDemo />,
  },
  // Not a 14th research unit — unit 0 marks it as infrastructure: the Fluent
  // redesign epic's foundation feature, proving PrimnoxFluentProvider's theme
  // renders real components correctly before any screen depends on it.
  {
    id: 'fluent-foundation',
    unit: 0,
    title: 'Fluent foundation',
    blurb: 'Theme tokens, radius, and shadow proved against real Fluent v9 components.',
    render: () => <FluentFoundationDemo />,
  },
  // Also infrastructure (unit 0): the study module's lesson renderer, playing
  // a lesson the backend drawing pipeline built from its AVL engine.
  {
    id: 'study-pipeline',
    unit: 0,
    title: 'Study drawing pipeline',
    blurb: 'An engine-computed AVL lesson: drawn beats, captions, and predictions to answer.',
    render: () => <StudyPipelineDemo />,
  },
  // The real Study screen against a running backend, outside the account
  // gate, so it can be checked with a scratch profile that isn't signed in.
  {
    id: 'study-screen',
    unit: 0,
    title: 'Study screen (live backend)',
    blurb: 'The in-app Study view: new lessons, built-in lessons, saved progress. Needs the backend running.',
    render: () => (
      <PrimnoxFluentProvider>
        <div style={{ height: '100vh' }}><StudyView /></div>
      </PrimnoxFluentProvider>
    ),
  },
]

function Gallery() {
  const [activeId, setActiveId] = useState(PROTOS[0].id)
  const active = PROTOS.find((p) => p.id === activeId) ?? PROTOS[0]

  return (
    <div className="flex h-screen overflow-hidden bg-bg text-on-surface">
      <nav
        aria-label="Prototypes"
        className="flex w-72 shrink-0 flex-col overflow-y-auto border-r border-on-surface/15"
      >
        <div className="border-b border-on-surface/15 px-4 py-3">
          <div className="text-xs uppercase tracking-widest text-on-surface/60">
            UI research
          </div>
          <div className="mt-1 text-sm">
            {PROTOS.length} prototypes
          </div>
        </div>

        {PROTOS.map((p) => {
          const isActive = p.id === active.id
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setActiveId(p.id)}
              // aria-current, not colour alone: the active row has to be
              // announced, and DESIGN.md's accessibility line forbids using
              // the accent as the only signal.
              aria-current={isActive ? 'page' : undefined}
              className={[
                'border-b border-on-surface/10 px-4 py-3 text-left transition-none',
                isActive
                  ? 'bg-on-surface/10 text-on-surface'
                  : 'text-on-surface/70 hover:bg-on-surface/5',
              ].join(' ')}
            >
              <div className="flex items-baseline gap-2">
                <span className="text-xs tabular-nums text-on-surface/50">
                  {String(p.unit).padStart(2, '0')}
                </span>
                <span className="text-sm">{p.title}</span>
              </div>
              <p className="mt-1 text-xs leading-snug text-on-surface/50">
                {p.blurb}
              </p>
            </button>
          )
        })}
      </nav>

      <main className="min-w-0 flex-1 overflow-auto">
        {/* Remounting on id change rather than letting React reconcile: these
            prototypes were written independently and several hold timers and
            intervals. Reusing one's tree for another leaks them. */}
        <React.Fragment key={active.id}>{active.render()}</React.Fragment>
      </main>
    </div>
  )
}

initTheme()

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <MotionConfig reducedMotion="user">
      <Gallery />
    </MotionConfig>
  </React.StrictMode>,
)
