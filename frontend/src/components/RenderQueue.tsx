"use client";

import { useEffect, useState } from "react";

interface QueueJob {
  job_id: string;
  status: string;
  progress: number;
  stage?: string;
  job_type?: string;
  message: string;
  result?: {
    video_filename?: string;
    movie_filename?: string;
    url?: string;
  } | null;
}

interface RenderQueueProps {
  apiBase: string;
  onVideoReady: (url: string, label: string) => void;
}

export default function RenderQueue({ apiBase, onVideoReady }: RenderQueueProps) {
  const [jobs, setJobs] = useState<QueueJob[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadJobs = async () => {
    try {
      const res = await fetch(`${apiBase}/api/jobs?limit=25`);
      if (res.ok) {
        const data = await res.json();
        setJobs(data.jobs || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadJobs();
    const timer = setInterval(loadJobs, 4000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCancel = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await fetch(`${apiBase}/api/jobs/${jobId}/cancel`, { method: "POST" });
      await loadJobs();
    } finally {
      setBusyId(null);
    }
  };

  const handleRetry = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await fetch(`${apiBase}/api/jobs/${jobId}/retry`, { method: "POST" });
      await loadJobs();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            Production Render Queue (SQLite)
          </h2>
          <p className="text-[11px] text-slate-400">
            Persistent job history with live stage tracking, Cancel, and Retry
          </p>
        </div>
        <button
          onClick={loadJobs}
          className="text-xs text-cyan-400 hover:underline cursor-pointer"
        >
          Refresh
        </button>
      </div>

      {jobs.length === 0 ? (
        <p className="text-xs text-slate-500">No jobs recorded yet.</p>
      ) : (
        <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
          {jobs.map((j) => {
            const filename = j.result?.movie_filename || j.result?.video_filename;
            const playUrl =
              j.result?.url ||
              (j.result?.movie_filename
                ? `/api/movies/${j.result.movie_filename}`
                : j.result?.video_filename
                ? `/api/videos/${j.result.video_filename}`
                : null);

            return (
              <div
                key={j.job_id}
                className="bg-slate-950 border border-slate-800 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-slate-300">{j.job_id}</span>
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px]">
                      {j.job_type || "render"}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                        j.status === "completed"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : j.status === "failed"
                          ? "bg-red-500/15 text-red-300"
                          : j.status === "cancelled"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-cyan-500/15 text-cyan-300"
                      }`}
                    >
                      {j.status} ({j.progress}%)
                    </span>
                    {j.stage && (
                      <span className="text-[10px] text-slate-500">{j.stage}</span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-400 truncate">{j.message}</p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {(j.status === "queued" || j.status === "running") && (
                    <button
                      onClick={() => handleCancel(j.job_id)}
                      disabled={busyId === j.job_id}
                      className="px-2.5 py-1 rounded bg-amber-600/20 text-amber-300 border border-amber-500/30 hover:bg-amber-600/30 cursor-pointer"
                    >
                      Cancel
                    </button>
                  )}
                  {(j.status === "failed" || j.status === "cancelled") && (
                    <button
                      onClick={() => handleRetry(j.job_id)}
                      disabled={busyId === j.job_id}
                      className="px-2.5 py-1 rounded bg-cyan-600/20 text-cyan-300 border border-cyan-500/30 hover:bg-cyan-600/30 cursor-pointer"
                    >
                      Retry
                    </button>
                  )}
                  {j.status === "completed" && playUrl && filename && (
                    <button
                      onClick={() =>
                        onVideoReady(
                          playUrl.startsWith("http") ? playUrl : `${apiBase}${playUrl}`,
                          filename
                        )
                      }
                      className="px-2.5 py-1 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-600/30 cursor-pointer"
                    >
                      Play
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
