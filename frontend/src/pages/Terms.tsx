import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Meta } from '../components/ui';

export default function Terms() {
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
          <h1 className="text-base font-medium text-[var(--tx)]">Terms and conditions</h1>
          <Meta
            className="text-xs text-[var(--mu)] mt-1"
            items={['Effective November 11, 2026', 'Version 2.4']}
          />
        </div>

        <div className="divide-y divide-[var(--ln)] text-[13px] leading-relaxed text-[var(--mu)]">
          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              1. License and local usage
            </h2>
            <p>
              Content Factory is licensed for local production, compilation, and automated assembly of audiovisual content. By running this software, you agree to operate in compliance with applicable copyright laws, fair-use guidelines, and platform distribution terms.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              2. Ownership of produced content
            </h2>
            <p>
              You retain full intellectual property ownership of all videos, audio files, motion cards, and scripts assembled by your local pipeline instance. Content Factory claims no copyright, royalties, or commercial rights over your finished media outputs.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              3. Third-party media and asset rights
            </h2>
            <p>
              When using third-party assets, stock photography (such as Pexels), or public datasets, you are responsible for following the applicable third-party license terms, attribution rules, and commercial usage limits.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              4. System performance and storage notice
            </h2>
            <p>
              Video rendering and multi-track audio mixing involve intensive hardware operations. You are responsible for monitoring local disk space, CPU load, and background render processes. The software is provided as-is without warranties of uninterrupted operation.
            </p>
          </section>

          <section className="px-6 py-4 space-y-1.5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">
              5. Updates and modifications
            </h2>
            <p>
              These terms may be updated alongside new pipeline releases. Continued use of this local pipeline environment constitutes acceptance of the current terms.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
