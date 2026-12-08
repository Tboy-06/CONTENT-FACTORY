import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Meta } from '../components/ui';

export default function Privacy() {
  return (
    <div className="max-w-3xl mx-auto w-full py-4 space-y-4">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-[13px] text-[var(--mu)] hover:text-[var(--tx)] transition-colors duration-100"
      >
        <ArrowLeft size={14} />
        <span>Back to Overview</span>
      </Link>

      <div className="glass-panel divide-y divide-[var(--ln)]">
        <div className="px-6 py-5">
          <h1 className="text-base font-medium text-[var(--tx)]">Privacy policy</h1>
          <Meta
            className="text-xs text-[var(--mu)] mt-1"
            items={['Effective November 11, 2026', 'Updated November 2026']}
          />
        </div>

        <div className="divide-y divide-[var(--ln)] text-[13px] leading-relaxed text-[var(--mu)]">
          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              1. Architecture and data isolation
            </h2>
            <p>
              Content Factory uses an offline-first, local-data architecture. Video rendering, audio processing, frame extraction, and local knowledge graphs run on your workstation. Raw video footage, project timelines, and database records stay in your local folders and are not sent to any telemetry service.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              2. API credentials and external services
            </h2>
            <p>
              When optional cloud features are enabled (such as free-tier LLM routing, Pexels asset search, or external multimodal inference), credentials stored in your local configuration files are used only for direct HTTPS requests to the provider endpoints. API keys are masked in API responses, stored locally on your machine, and never synced to external servers.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              3. Local file storage and retention
            </h2>
            <p>
              Generated media assets, subtitles (.ass files), audio tracks, and temporary frame caches are written directly to your local file system under your configured workspace storage directories. You keep full ownership and deletion control over all intermediate files, render caches, and project metadata.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              4. Analytics and telemetry
            </h2>
            <p>
              This application does not use tracking cookies, third-party marketing pixels, or behavioral profiling. Session state, preferences, and theme selection are stored only in browser <code className="font-mono text-xs text-[var(--tx)]">localStorage</code> on your device.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              5. Contact and inquiries
            </h2>
            <p>
              For questions about local deployment, technical specifications, or security boundaries, refer to the repository documentation or contact your workspace administrator.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
