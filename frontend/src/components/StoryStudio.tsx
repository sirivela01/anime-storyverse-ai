"use client";

import { useEffect, useState } from "react";

interface CharacterProfile {
  character_id: string;
  name: string;
}

interface SceneAction {
  type: string;
  start: number;
  end: number;
}

interface ScreenplayScene {
  scene_number: number;
  scene_title: string;
  scene_description: string;
  character_id: string;
  environment_id: string;
  duration_seconds: number;
  actions: SceneAction[];
  camera_mode: string;
  expression: string;
  lighting_mood?: string;
  anime_style?: boolean;
  dialogue?: string | null;
  emotion: string;
}

interface Screenplay {
  screenplay_id?: string;
  movie_title: string;
  summary: string;
  total_duration_seconds: number;
  scenes: ScreenplayScene[];
}

interface SceneJobState {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  message: string;
  video_filename?: string;
}

interface StoryStudioProps {
  apiBase: string;
  characters: CharacterProfile[];
  onVideoReady: (filename: string) => void;
  onMovieReady: (movieUrl: string, filename: string) => void;
}

interface SceneAudioState {
  audio_filename: string;
  url: string;
  duration_seconds: number;
}

interface VideoProviderInfo {
  provider_id: string;
  name: string;
  configured: boolean;
  env_var: string;
}

interface AssembleJobState {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  message: string;
  movie_filename?: string;
  url?: string;
}

const SAMPLE_STORY =
  "At dusk in the ancient shrine courtyard, Kaito walks calmly beneath the crimson Torii gate. Sensing an ambush, his expression hardens with determination. He breaks into a sprint, leaps high into the air, and unleashes a glowing katana slash against the training pillar.";

const ACTION_TYPES = [
  "idle",
  "walk",
  "run",
  "jump",
  "turn",
  "draw_sword",
  "sword_slash",
  "defend",
  "hit_react",
];
const EXPRESSIONS = ["neutral", "happy", "angry", "determined", "surprised"];
const CAMERA_MODES = [
  "follow_dynamic",
  "hero_front",
  "side_tracking",
  "dramatic_low",
  "wide_battle",
  "over_shoulder_hero",
  "closeup_clash",
];
const ENVIRONMENTS = [
  "japanese_garden",
  "palace_gate",
  "mountain_temple",
  "night_battlefield",
];
const LIGHTING_MOODS = [
  "day_bright",
  "sunset_golden",
  "night_dramatic",
  "battle_storm",
];

export default function StoryStudio({
  apiBase,
  characters,
  onVideoReady,
  onMovieReady,
}: StoryStudioProps) {
  const [storyText, setStoryText] = useState<string>("");
  const [language, setLanguage] = useState<string>("English");
  const [targetDuration, setTargetDuration] = useState<number>(24);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [missingKeyWarning, setMissingKeyWarning] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [screenplay, setScreenplay] = useState<Screenplay | null>(null);
  const [savedScreenplays, setSavedScreenplays] = useState<Screenplay[]>([]);
  const [sceneJobs, setSceneJobs] = useState<Record<number, SceneJobState>>({});
  const [sceneAudios, setSceneAudios] = useState<Record<number, SceneAudioState>>({});
  const [generatingVoice, setGeneratingVoice] = useState<Record<number, boolean>>({});
  const [lipsyncEnabled, setLipsyncEnabled] = useState<Record<number, boolean>>({});
  const [lipsyncFiles, setLipsyncFiles] = useState<Record<number, string>>({});
  const [bgmTracks, setBgmTracks] = useState<string[]>([]);
  const [selectedBgm, setSelectedBgm] = useState<string>("");
  const [includeSubtitles, setIncludeSubtitles] = useState<boolean>(true);
  const [assembleJob, setAssembleJob] = useState<AssembleJobState | null>(null);
  const [videoProviders, setVideoProviders] = useState<VideoProviderInfo[]>([]);
  const [sceneRenderMode, setSceneRenderMode] = useState<Record<number, "blender_3d" | "ai_video">>({});
  const [sceneProviderId, setSceneProviderId] = useState<Record<number, string>>({});
  const [sceneClipSource, setSceneClipSource] = useState<Record<number, "3D" | "AI Video">>({});

  const loadSavedScreenplays = async () => {
    try {
      const res = await fetch(`${apiBase}/api/screenplays`);
      if (res.ok) {
        const data = await res.json();
        setSavedScreenplays(data.screenplays || []);
      }
    } catch {
      // ignore
    }
  };

  const loadBgmTracks = async () => {
    try {
      const res = await fetch(`${apiBase}/api/bgm`);
      if (res.ok) {
        const data = await res.json();
        setBgmTracks((data.bgm_tracks || []).map((t: { filename: string }) => t.filename));
      }
    } catch {
      // ignore
    }
  };

  const loadVideoProviders = async () => {
    try {
      const res = await fetch(`${apiBase}/api/video-providers`);
      if (res.ok) {
        const data = await res.json();
        setVideoProviders(data.providers || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadSavedScreenplays();
    loadBgmTracks();
    loadVideoProviders();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Poll any active scene jobs
  useEffect(() => {
    const activeEntries = Object.entries(sceneJobs).filter(
      ([, j]) => j.status === "queued" || j.status === "running"
    );
    if (activeEntries.length === 0) return;

    const timer = setInterval(async () => {
      for (const [sceneNumStr, j] of activeEntries) {
        const sceneNum = Number(sceneNumStr);
        try {
          const res = await fetch(`${apiBase}/api/jobs/${j.job_id}`);
          if (res.ok) {
            const data = await res.json();
            setSceneJobs((prev) => ({
              ...prev,
              [sceneNum]: {
                job_id: data.job_id,
                status: data.status,
                progress: data.progress,
                message: data.message,
                video_filename: data.result?.video_filename,
              },
            }));
            if (data.status === "completed" && data.result?.video_filename) {
              onVideoReady(data.result.video_filename);
            }
          }
        } catch {
          // ignore transient poll error
        }
      }
    }, 1500);

    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sceneJobs]);

  // Poll movie assembly job via SSE stream
  useEffect(() => {
    if (!assembleJob || (assembleJob.status !== "queued" && assembleJob.status !== "running")) return;
    const es = new EventSource(`${apiBase}/api/jobs/${assembleJob.job_id}/stream`);
    es.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        setAssembleJob({
          job_id: data.job_id,
          status: data.status,
          progress: data.progress,
          message: `${data.stage || data.status}: ${data.message}`,
          movie_filename: data.result?.movie_filename,
          url: data.result?.url,
        });
        if (data.status === "completed" && data.result?.url && data.result?.movie_filename) {
          onMovieReady(data.result.url, data.result.movie_filename);
          es.close();
        } else if (data.status === "failed" || data.status === "cancelled") {
          es.close();
        }
      } catch {
        // ignore
      }
    };
    es.onerror = () => es.close();
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assembleJob?.job_id, assembleJob?.status]);

  const handleGenerateVoice = async (scene: ScreenplayScene) => {
    if (!scene.dialogue?.trim()) return;
    setGeneratingVoice((p) => ({ ...p, [scene.scene_number]: true }));
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/voice/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: scene.dialogue.trim(),
          character_id: scene.character_id,
          scene_number: scene.scene_number,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.detail || `HTTP ${res.status}`);
      }
      setSceneAudios((p) => ({
        ...p,
        [scene.scene_number]: {
          audio_filename: data.audio_filename,
          url: data.url,
          duration_seconds: data.duration_seconds,
        },
      }));
      setLipsyncEnabled((p) => ({ ...p, [scene.scene_number]: true }));
      // Pre-generate lip-sync JSON right after voice generation
      const lsRes = await fetch(`${apiBase}/api/lipsync/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          audio_filename: data.audio_filename,
          scene_id: `scene_${scene.scene_number}`,
          fps: 24,
        }),
      });
      if (lsRes.ok) {
        const lsData = await lsRes.json();
        if (lsData.lipsync_file) {
          setLipsyncFiles((p) => ({ ...p, [scene.scene_number]: lsData.lipsync_file }));
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate voice");
    } finally {
      setGeneratingVoice((p) => ({ ...p, [scene.scene_number]: false }));
    }
  };

  const handleBgmUpload = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(`${apiBase}/api/bgm/upload`, { method: "POST", body: fd });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      await loadBgmTracks();
      if (data.filename) setSelectedBgm(data.filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload BGM");
    }
  };

  const handleAssembleMovie = async () => {
    if (!screenplay?.scenes.length) return;
    const videoFiles: string[] = [];
    const audioFiles: (string | null)[] = [];
    const dialogues: (string | null)[] = [];
    for (const s of screenplay.scenes) {
      const vf = sceneJobs[s.scene_number]?.video_filename;
      if (!vf) {
        setError(`Scene ${s.scene_number} must be rendered before assembling the full movie.`);
        return;
      }
      videoFiles.push(vf);
      audioFiles.push(sceneAudios[s.scene_number]?.audio_filename || null);
      dialogues.push(s.dialogue || null);
    }

    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/movies/assemble`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          screenplay_id: screenplay.screenplay_id || "custom",
          scene_video_files: videoFiles,
          scene_audio_files: audioFiles,
          dialogues,
          include_subtitles: includeSubtitles,
          bgm_track: selectedBgm || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      setAssembleJob({
        job_id: data.job_id,
        status: data.status,
        progress: data.progress,
        message: data.message,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assemble movie");
    }
  };

  const handleAnalyze = async () => {
    if (!storyText.trim()) return;
    setAnalyzing(true);
    setError(null);
    setMissingKeyWarning(null);
    try {
      const res = await fetch(`${apiBase}/api/story/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          story_text: storyText.trim(),
          language,
          target_duration_seconds: targetDuration,
          style: "3d_anime",
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        const detail = data?.detail || `HTTP ${res.status}`;
        if (res.status === 503 || String(detail).includes("GEMINI_API_KEY")) {
          setMissingKeyWarning(String(detail));
        } else {
          setError(String(detail));
        }
        return;
      }
      setScreenplay(data.screenplay);
      setSceneJobs({});
      loadSavedScreenplays();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze story");
    } finally {
      setAnalyzing(false);
    }
  };

  const updateScene = (idx: number, patch: Partial<ScreenplayScene>) => {
    if (!screenplay) return;
    setScreenplay({
      ...screenplay,
      scenes: screenplay.scenes.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    });
  };

  const updateSceneAction = (sceneIdx: number, actIdx: number, patch: Partial<SceneAction>) => {
    if (!screenplay) return;
    const scene = screenplay.scenes[sceneIdx];
    const nextActions = scene.actions.map((a, i) => (i === actIdx ? { ...a, ...patch } : a));
    updateScene(sceneIdx, { actions: nextActions });
  };

  const renderSingleScene = async (scene: ScreenplayScene) => {
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/story/render-scene`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scene_number: scene.scene_number,
          scene_title: scene.scene_title,
          character_id: scene.character_id,
          environment_id: scene.environment_id,
          duration_seconds: scene.duration_seconds,
          fps: 24,
          width: 960,
          height: 540,
          actions: scene.actions,
          camera_mode: scene.camera_mode,
          expression: scene.expression,
          lighting_mood: scene.lighting_mood || "sunset_golden",
          anime_style: scene.anime_style ?? true,
          lipsync_file:
            lipsyncEnabled[scene.scene_number] && lipsyncFiles[scene.scene_number]
              ? lipsyncFiles[scene.scene_number]
              : null,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const jobData = await res.json();
      setSceneClipSource((p) => ({ ...p, [scene.scene_number]: "3D" }));
      setSceneJobs((prev) => ({
        ...prev,
        [scene.scene_number]: {
          job_id: jobData.job_id,
          status: jobData.status,
          progress: jobData.progress,
          message: jobData.message,
        },
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit scene render");
    }
  };

  const renderAiShot = async (scene: ScreenplayScene) => {
    setError(null);
    const pid = sceneProviderId[scene.scene_number] || "veo";
    try {
      const res = await fetch(`${apiBase}/api/scenes/scene_${scene.scene_number}/generate-ai-shot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider_id: pid,
          prompt: `3D anime style shot: ${scene.scene_title}. ${scene.scene_description}`,
          duration_seconds: Math.min(10, Math.max(4, scene.duration_seconds)),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      setSceneClipSource((p) => ({ ...p, [scene.scene_number]: "AI Video" }));
      setSceneJobs((prev) => ({
        ...prev,
        [scene.scene_number]: {
          job_id: data.job_id,
          status: data.status,
          progress: data.progress,
          message: data.message,
        },
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit AI shot");
    }
  };

  const renderAllScenes = async () => {
    if (!screenplay?.scenes.length) return;
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/story/render-all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenes: screenplay.scenes.map((s) => ({
            scene_number: s.scene_number,
            scene_title: s.scene_title,
            character_id: s.character_id,
            environment_id: s.environment_id,
            duration_seconds: s.duration_seconds,
            fps: 24,
            width: 960,
            height: 540,
            actions: s.actions,
            camera_mode: s.camera_mode,
            expression: s.expression,
            lighting_mood: s.lighting_mood || "sunset_golden",
            anime_style: s.anime_style ?? true,
          })),
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const nextJobs: Record<number, SceneJobState> = {};
      for (const item of data.scene_jobs || []) {
        nextJobs[item.scene_number] = {
          job_id: item.job_id,
          status: "queued",
          progress: 0,
          message: `Queued (Scene ${item.scene_number})`,
        };
      }
      setSceneJobs(nextJobs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit batch render");
    }
  };

  return (
    <section className="bg-slate-900/70 border border-slate-800 rounded-2xl p-6 space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-fuchsia-500/15 text-fuchsia-300 text-[11px] font-semibold uppercase tracking-wider mb-1">
            Step 3 • AI Story Director (Gemini Structured Outputs)
          </div>
          <h2 className="text-xl font-bold text-slate-100">Story Studio &amp; Screenplay Editor</h2>
        </div>

        <div className="flex items-center gap-2">
          {savedScreenplays.length > 0 && (
            <select
              onChange={(e) => {
                const found = savedScreenplays.find((s) => s.screenplay_id === e.target.value);
                if (found) {
                  setScreenplay(found);
                  setSceneJobs({});
                }
              }}
              defaultValue=""
              className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-300"
            >
              <option value="" disabled>
                Load Saved Screenplay ({savedScreenplays.length})
              </option>
              {savedScreenplays.map((sp) => (
                <option key={sp.screenplay_id} value={sp.screenplay_id}>
                  {sp.movie_title} ({sp.scenes?.length || 0} scenes)
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => setStoryText(SAMPLE_STORY)}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 cursor-pointer"
          >
            Load Sample Warrior Story
          </button>
        </div>
      </div>

      {missingKeyWarning && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-200 text-xs space-y-1">
          <div className="font-semibold text-amber-300">GEMINI_API_KEY Required</div>
          <p>{missingKeyWarning}</p>
        </div>
      )}

      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs">
          {error}
        </div>
      )}

      {/* Story Input Form */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <div className="lg:col-span-3">
          <textarea
            rows={4}
            value={storyText}
            onChange={(e) => setStoryText(e.target.value)}
            placeholder="Write or paste your anime story here... Gemini AI Director will break it into 3D scenes, character actions, camera angles, and facial expressions."
            className="w-full bg-slate-950 border border-slate-700 rounded-xl p-3.5 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-fuchsia-500"
          />
        </div>

        <div className="space-y-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Language</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2"
            >
              <option value="English">English</option>
              <option value="Telugu">Telugu</option>
              <option value="Hindi">Hindi</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Target Duration</label>
            <select
              value={targetDuration}
              onChange={(e) => setTargetDuration(Number(e.target.value))}
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2"
            >
              <option value={12}>12 seconds</option>
              <option value={24}>24 seconds</option>
              <option value={36}>36 seconds</option>
            </select>
          </div>
          <button
            onClick={handleAnalyze}
            disabled={analyzing || !storyText.trim()}
            className="w-full py-2.5 px-4 rounded-xl font-semibold text-sm bg-gradient-to-r from-fuchsia-600 to-cyan-600 hover:from-fuchsia-500 hover:to-cyan-500 disabled:opacity-50 cursor-pointer"
          >
            {analyzing ? "Directing Screenplay..." : "Generate Screenplay"}
          </button>
        </div>
      </div>

      {/* Screenplay Scene Cards */}
      {screenplay && (
        <div className="space-y-4 pt-2 border-t border-slate-800">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h3 className="text-lg font-bold text-cyan-300">{screenplay.movie_title}</h3>
              <p className="text-xs text-slate-400">{screenplay.summary}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <label className="text-xs px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 cursor-pointer">
                Upload BGM
                <input
                  type="file"
                  accept=".mp3,.wav"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleBgmUpload(f);
                  }}
                />
              </label>
              {bgmTracks.length > 0 && (
                <select
                  value={selectedBgm}
                  onChange={(e) => setSelectedBgm(e.target.value)}
                  className="bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5 text-xs text-slate-200"
                >
                  <option value="">No BGM</option>
                  {bgmTracks.map((t) => (
                    <option key={t} value={t}>
                      BGM: {t}
                    </option>
                  ))}
                </select>
              )}
              <label className="flex items-center gap-1.5 text-xs text-slate-300 mr-2">
                <input
                  type="checkbox"
                  checked={includeSubtitles}
                  onChange={(e) => setIncludeSubtitles(e.target.checked)}
                />
                Burn Subtitles
              </label>
              <button
                onClick={renderAllScenes}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white cursor-pointer"
              >
                Render All Scenes ({screenplay.scenes.length})
              </button>
              <button
                onClick={handleAssembleMovie}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white cursor-pointer"
              >
                Assemble Full Movie
              </button>
            </div>
          </div>

          {assembleJob && (
            <div className="bg-slate-950 border border-emerald-500/30 rounded-xl p-3 space-y-2 text-xs">
              <div className="flex justify-between items-center">
                <span className="font-semibold text-emerald-300">
                  Movie Assembly: {assembleJob.status} ({assembleJob.progress}%)
                </span>
                {assembleJob.url && assembleJob.movie_filename && (
                  <a
                    href={`${apiBase}${assembleJob.url}`}
                    download={assembleJob.movie_filename}
                    className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                  >
                    Download MP4
                  </a>
                )}
              </div>
              <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-emerald-500 to-cyan-400 transition-all"
                  style={{ width: `${assembleJob.progress}%` }}
                />
              </div>
              <div className="text-slate-400">{assembleJob.message}</div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {screenplay.scenes.map((scene, sIdx) => {
              const sJob = sceneJobs[scene.scene_number];
              const isBusy = sJob?.status === "queued" || sJob?.status === "running";
              return (
                <div
                  key={scene.scene_number}
                  className="bg-slate-950 border border-slate-800 rounded-xl p-4 space-y-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="px-2 py-0.5 rounded bg-fuchsia-500/15 text-fuchsia-300 font-semibold">
                      Scene {scene.scene_number} • {scene.duration_seconds}s
                    </span>
                    <div className="flex items-center gap-1.5 text-[10px]">
                      {sceneClipSource[scene.scene_number] && (
                        <span className="px-1.5 py-0.5 rounded bg-fuchsia-500/20 text-fuchsia-300 font-semibold">
                          {sceneClipSource[scene.scene_number]}
                        </span>
                      )}
                      <span
                        className={`px-1.5 py-0.5 rounded ${
                          sJob?.video_filename
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-slate-800 text-slate-500"
                        }`}
                      >
                        {sJob?.video_filename ? "Video ✓" : "Video Pending"}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded ${
                          sceneAudios[scene.scene_number]
                            ? "bg-cyan-500/15 text-cyan-300"
                            : "bg-slate-800 text-slate-500"
                        }`}
                      >
                        {sceneAudios[scene.scene_number] ? "Voice ✓" : "Voice Pending"}
                      </span>
                    </div>
                  </div>
                  <input
                    type="text"
                    value={scene.scene_title}
                    onChange={(e) => updateScene(sIdx, { scene_title: e.target.value })}
                    className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1 font-semibold text-slate-100"
                  />

                  <p className="text-slate-400 text-[11px]">{scene.scene_description}</p>

                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <label className="block text-slate-500 mb-0.5">Character</label>
                      <select
                        value={scene.character_id}
                        onChange={(e) => updateScene(sIdx, { character_id: e.target.value })}
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                      >
                        {characters.map((c) => (
                          <option key={c.character_id} value={c.character_id}>
                            {c.character_id}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-slate-500 mb-0.5">Expression</label>
                      <select
                        value={scene.expression}
                        onChange={(e) => updateScene(sIdx, { expression: e.target.value })}
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                      >
                        {EXPRESSIONS.map((ex) => (
                          <option key={ex} value={ex}>
                            {ex}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-slate-500 mb-0.5">Camera</label>
                      <select
                        value={scene.camera_mode}
                        onChange={(e) => updateScene(sIdx, { camera_mode: e.target.value })}
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                      >
                        {CAMERA_MODES.map((cm) => (
                          <option key={cm} value={cm}>
                            {cm}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-slate-500 mb-0.5">Environment</label>
                      <select
                        value={scene.environment_id || "japanese_garden"}
                        onChange={(e) => updateScene(sIdx, { environment_id: e.target.value })}
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                      >
                        {ENVIRONMENTS.map((env) => (
                          <option key={env} value={env}>
                            {env}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-slate-500 mb-0.5">Lighting Mood</label>
                      <select
                        value={scene.lighting_mood || "sunset_golden"}
                        onChange={(e) => updateScene(sIdx, { lighting_mood: e.target.value })}
                        className="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                      >
                        {LIGHTING_MOODS.map((lm) => (
                          <option key={lm} value={lm}>
                            {lm}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <label className="flex items-center gap-2 text-[11px] text-cyan-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={scene.anime_style ?? true}
                      onChange={(e) => updateScene(sIdx, { anime_style: e.target.checked })}
                    />
                    Anime Cel-Shader &amp; Outlines
                  </label>

                  <div>
                    <label className="block text-slate-500 mb-0.5">Dialogue</label>
                    <input
                      type="text"
                      value={scene.dialogue || ""}
                      onChange={(e) => updateScene(sIdx, { dialogue: e.target.value })}
                      placeholder="Optional spoken line..."
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-200"
                    />
                  </div>

                  <div className="space-y-1">
                    <div className="text-slate-500">Actions Timeline</div>
                    {scene.actions.map((act, aIdx) => (
                      <div key={aIdx} className="flex items-center gap-1.5">
                        <select
                          value={act.type}
                          onChange={(e) =>
                            updateSceneAction(sIdx, aIdx, { type: e.target.value })
                          }
                          className="flex-1 bg-slate-900 border border-slate-700 rounded px-1.5 py-1"
                        >
                          {ACTION_TYPES.map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                        <input
                          type="number"
                          step="0.5"
                          value={act.start}
                          onChange={(e) =>
                            updateSceneAction(sIdx, aIdx, { start: Number(e.target.value) })
                          }
                          className="w-14 bg-slate-900 border border-slate-700 rounded px-1 py-1 text-center"
                        />
                        <span className="text-slate-600">–</span>
                        <input
                          type="number"
                          step="0.5"
                          value={act.end}
                          onChange={(e) =>
                            updateSceneAction(sIdx, aIdx, { end: Number(e.target.value) })
                          }
                          className="w-14 bg-slate-900 border border-slate-700 rounded px-1 py-1 text-center"
                        />
                      </div>
                    ))}
                  </div>

                  {/* Render Mode: Blender 3D vs AI Video */}
                  <div className="bg-slate-900/70 border border-slate-800 rounded-lg p-2 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-slate-400">Render Mode:</span>
                      <select
                        value={sceneRenderMode[scene.scene_number] || "blender_3d"}
                        onChange={(e) =>
                          setSceneRenderMode((p) => ({
                            ...p,
                            [scene.scene_number]: e.target.value as "blender_3d" | "ai_video",
                          }))
                        }
                        className="bg-slate-950 border border-slate-700 rounded px-2 py-0.5"
                      >
                        <option value="blender_3d">Blender 3D</option>
                        <option value="ai_video">AI Video (Veo / Kling)</option>
                      </select>
                    </div>
                    {(sceneRenderMode[scene.scene_number] || "blender_3d") === "ai_video" && (
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <select
                          value={sceneProviderId[scene.scene_number] || "veo"}
                          onChange={(e) =>
                            setSceneProviderId((p) => ({
                              ...p,
                              [scene.scene_number]: e.target.value,
                            }))
                          }
                          className="bg-slate-950 border border-slate-700 rounded px-2 py-0.5"
                        >
                          {videoProviders.map((vp) => (
                            <option key={vp.provider_id} value={vp.provider_id}>
                              {vp.name} {vp.configured ? "✓" : "(No Key)"}
                            </option>
                          ))}
                        </select>
                        {(() => {
                          const pid = sceneProviderId[scene.scene_number] || "veo";
                          const info = videoProviders.find((v) => v.provider_id === pid);
                          if (info && !info.configured) {
                            return (
                              <span className="text-amber-300">
                                Missing {info.env_var}
                              </span>
                            );
                          }
                          return null;
                        })()}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <div className="flex items-center gap-2">
                      {(sceneRenderMode[scene.scene_number] || "blender_3d") === "ai_video" ? (
                        <button
                          onClick={() => renderAiShot(scene)}
                          disabled={isBusy}
                          className="px-3 py-1.5 rounded-lg bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-50 font-semibold cursor-pointer"
                        >
                          {isBusy ? `Generating (${sJob.progress}%)` : "Generate AI Shot"}
                        </button>
                      ) : (
                        <button
                          onClick={() => renderSingleScene(scene)}
                          disabled={isBusy}
                          className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 disabled:opacity-50 font-semibold cursor-pointer"
                        >
                          {isBusy ? `Rendering (${sJob.progress}%)` : "Render Scene"}
                        </button>
                      )}
                      <button
                        onClick={() => handleGenerateVoice(scene)}
                        disabled={generatingVoice[scene.scene_number] || !scene.dialogue?.trim()}
                        className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 font-semibold cursor-pointer"
                      >
                        {generatingVoice[scene.scene_number] ? "Generating..." : "Generate Voice"}
                      </button>
                    </div>
                    {sJob?.video_filename && (
                      <button
                        onClick={() => onVideoReady(sJob.video_filename!)}
                        className="text-cyan-300 hover:underline font-mono cursor-pointer"
                      >
                        Play {sJob.video_filename}
                      </button>
                    )}
                  </div>

                  {sceneAudios[scene.scene_number] && (
                    <div className="space-y-1.5">
                      <label className="flex items-center gap-2 text-[11px] text-cyan-300 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={!!lipsyncEnabled[scene.scene_number]}
                          onChange={(e) =>
                            setLipsyncEnabled((p) => ({
                              ...p,
                              [scene.scene_number]: e.target.checked,
                            }))
                          }
                        />
                        Enable Automated Lip-Sync in 3D Render
                      </label>
                      <audio
                        controls
                        src={`${apiBase}${sceneAudios[scene.scene_number].url}`}
                        className="w-full h-8"
                      />
                    </div>
                  )}

                  {sJob && (
                    <div className="space-y-1">
                      <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-rose-500 to-cyan-400 transition-all"
                          style={{ width: `${sJob.progress}%` }}
                        />
                      </div>
                      <div className="text-[11px] text-slate-400">{sJob.message}</div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
