/**
 * The job's rendered video asset, but only if its file is still on disk.
 * Old outputs get archived or deleted, and failed jobs can keep a record of a video
 * that was never written; showing play/export buttons for those leads nowhere.
 */
export function findPlayableVideo(job: any): any | null {
  const asset = job?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  if (!asset) return null;
  if (asset.file_exists === false) return null;
  return asset;
}

export function hasPlayableVideo(job: any): boolean {
  return findPlayableVideo(job) !== null;
}
