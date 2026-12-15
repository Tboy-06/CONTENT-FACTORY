import { Search, Heart, MessageCircle, Bookmark, Share2, Disc3, Music2 } from 'lucide-react';

export type SafeZonePlatform = 'TikTok' | 'Shorts' | 'Reels';

interface SafeZoneOverlayProps {
  visible: boolean;
  platform?: SafeZonePlatform;
  channelName?: string;
  caption?: string;
}

const PLATFORM_GUIDES: Record<
  SafeZonePlatform,
  { topTab: string[]; rightLabel: string; safeBoxClass: string }
> = {
  TikTok: {
    topTab: ['Following', 'For you'],
    rightLabel: 'TikTok safe zone',
    safeBoxClass: 'inset-x-[8%] top-[13%] bottom-[22%]'
  },
  Shorts: {
    topTab: ['Subscriptions', 'Shorts'],
    rightLabel: 'YouTube Shorts safe zone',
    safeBoxClass: 'inset-x-[7%] top-[10%] bottom-[19%]'
  },
  Reels: {
    topTab: ['Reels'],
    rightLabel: 'Instagram Reels safe zone',
    safeBoxClass: 'inset-x-[8%] top-[12%] bottom-[21%]'
  }
};

export default function SafeZoneOverlay({
  visible,
  platform = 'TikTok',
  channelName = 'contentfactory',
  caption = 'Sample caption preview inside platform overlay'
}: SafeZoneOverlayProps) {
  if (!visible) return null;
  const guide = PLATFORM_GUIDES[platform] || PLATFORM_GUIDES.TikTok;

  return (
    <div className="absolute inset-0 pointer-events-none z-30 flex flex-col justify-between p-3 select-none overflow-hidden font-sans">
      {/* Top bar */}
      <div className="pt-2 px-1 flex items-center justify-between text-white/80">
        <div className="text-xs font-medium text-white/70">{platform}</div>
        <div className="flex items-center gap-3 text-xs font-medium">
          {guide.topTab.map((tab, idx) => (
            <span
              key={tab}
              className={
                idx === guide.topTab.length - 1
                  ? 'text-white font-medium border-b border-white pb-0.5'
                  : 'text-white/60'
              }
            >
              {tab}
            </span>
          ))}
        </div>
        <Search size={15} className="text-white/80" />
      </div>

      {/* Safe zone boundary guide */}
      <div
        className={`absolute ${guide.safeBoxClass} border border-dashed border-white/45 rounded-md pointer-events-none flex flex-col justify-between p-2`}
      >
        <div className="text-[11px] font-mono text-white/90 bg-black/75 px-2 py-0.5 rounded border border-white/20 w-fit">
          {guide.rightLabel}
        </div>
        <div className="text-right text-[11px] font-mono text-white/80 bg-black/75 px-2 py-0.5 rounded border border-white/20 w-fit self-end">
          Keep key text inside
        </div>
      </div>

      {/* Bottom caption & right occlusion column */}
      <div className="flex items-end justify-between w-full pb-2">
        <div className="flex-1 pr-14 text-left">
          <div className="font-medium text-white text-xs flex items-center gap-1.5 mb-1">
            <span>@{channelName}</span>
            <span className="text-[11px] bg-white/20 text-white font-normal px-1.5 py-0.5 rounded">
              {platform === 'Shorts' ? 'Subscribe' : 'Follow'}
            </span>
          </div>
          <p className="text-[11px] text-white/90 line-clamp-2 leading-snug mb-1.5 font-normal">
            {caption}
          </p>
          <div className="flex items-center gap-1.5 text-[11px] text-white/75 font-mono">
            <Music2 size={11} className="shrink-0" />
            <span className="truncate">Original audio (-14 LUFS)</span>
          </div>
        </div>

        <div className="flex flex-col items-center gap-3 pb-1">
          <div className="relative mb-1">
            <div className="w-8 h-8 rounded-md border border-white/50 bg-slate-800 flex items-center justify-center font-mono text-[11px] text-white">
              CF
            </div>
            <div className="absolute -bottom-1 left-1/2 -translate-x-1/2 w-3.5 h-3.5 bg-slate-700 border border-white/40 rounded-xs flex items-center justify-center text-[11px] font-medium text-white">
              +
            </div>
          </div>

          <div className="flex flex-col items-center">
            <Heart size={18} className="text-white/85" />
            <span className="text-[11px] text-white/85 mt-0.5">Like</span>
          </div>

          <div className="flex flex-col items-center">
            <MessageCircle size={18} className="text-white/85" />
            <span className="text-[11px] text-white/85 mt-0.5">Reply</span>
          </div>

          {platform !== 'Shorts' && (
            <div className="flex flex-col items-center">
              <Bookmark size={18} className="text-white/85" />
              <span className="text-[11px] text-white/85 mt-0.5">Save</span>
            </div>
          )}

          <div className="flex flex-col items-center">
            <Share2 size={18} className="text-white/85" />
            <span className="text-[11px] text-white/85 mt-0.5">Share</span>
          </div>

          <div className="w-6 h-6 rounded-md bg-slate-900 border border-white/40 flex items-center justify-center text-white/85 mt-1">
            <Disc3 size={13} />
          </div>
        </div>
      </div>
    </div>
  );
}
