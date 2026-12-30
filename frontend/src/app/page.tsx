"use client";

import { useEffect, useState } from "react";
import StoryStudio from "@/components/StoryStudio";
import RenderQueue from "@/components/RenderQueue";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface HealthStatus {
  status: string;
  blender_available: boolean;
  blender_path: string | null;
  ffmpeg_available: boolean;
  ffmpeg_path: string | null;
  ffprobe_available?: boolean;
  rhubarb_lipsync_available?: boolean;
  gemini_api_key_configured?: boolean;
  elevenlabs_api_key_configured?: boolean;
  queue_backend?: string;
  storage_backend?: string;
}

interface VideoItem {
  filename: string;
  size_bytes: number;
  url: string;
}

interface CharacterProfile {
  character_id: string;
  name: string;
  height_scale: number;
  hair_color: string;
  eye_color: string;
  jacket_color: string;
  accent_color?: string;
  voice_id?: string | null;
  source?: string;
  has_armature?: boolean;
  has_shape_keys?: boolean;
  supported_actions: string[];
  supported_expressions: string[];
}

interface VoiceOption {
  voice_id: string;
  name: string;
  category?: string;
}

interface ActionStep {
  type: string;
  start: number;
  end: number;
}

interface RenderJob {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: number;
  stage?: string;
  elapsed_seconds?: number;
  message: string;
  result?: {
    video_filename: string;
    frames_count: number;
    fps: number;
    duration_seconds: number;
    resolution: string;
    engine: string;
  } | null;
}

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
  { id: "follow_dynamic", label: "Follow Dynamic" },
  { id: "hero_front", label: "Hero Front" },
  { id: "side_tracking", label: "Side Tracking" },
  { id: "dramatic_low", label: "Dramatic Low Angle" },
  { id: "wide_battle", label: "Wide Battle (Multi-Char)" },
  { id: "over_shoulder_hero", label: "Over-the-Shoulder Hero" },
  { id: "closeup_clash", label: "Close-Up Clash" },
];

export default function Home() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [characters, setCharacters] = useState<CharacterProfile[]>([]);
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [voiceWarning, setVoiceWarning] = useState<string | null>(null);
  const [selectedVideoUrl, setSelectedVideoUrl] = useState<string | null>(null);
  const [selectedVideoLabel, setSelectedVideoLabel] = useState<string | null>(null);

  // Scene Studio state
  const [selectedCharId, setSelectedCharId] = useState<string>("warrior_v1");
  const [charVoiceId, setCharVoiceId] = useState<string>("");
  const [savingVoice, setSavingVoice] = useState<boolean>(false);
  const [expression, setExpression] = useState<string>("determined");
  const [cameraMode, setCameraMode] = useState<string>("follow_dynamic");
  const [actions, setActions] = useState<ActionStep[]>([
    { type: "walk", start: 0.0, end: 3.0 },
    { type: "run", start: 3.0, end: 6.0 },
    { type: "jump", start: 6.0, end: 8.0 },
    { type: "sword_slash", start: 8.0, end: 12.0 },
  ]);
  const [fps, setFps] = useState<number>(24);
  const [resolution, setResolution] = useState<"960x540" | "1280x720">("960x540");
  const [environmentId, setEnvironmentId] = useState<string>("japanese_garden");
  const [lightingMood, setLightingMood] = useState<string>("sunset_golden");
  const [animeStyle, setAnimeStyle] = useState<boolean>(true);
  const [combatDuelMode, setCombatDuelMode] = useState<boolean>(false);
  const [enemyCharId, setEnemyCharId] = useState<string>("warrior_v2");

  // New Character creator state
  const [showCreator, setShowCreator] = useState<boolean>(false);
  const [newName, setNewName] = useState<string>("");
  const [newHair, setNewHair] = useState<string>("#d9dce8");
  const [newEye, setNewEye] = useState<string>("#ff3b5c");
  const [newJacket, setNewJacket] = useState<string>("#2b1218");
  const [newAccent, setNewAccent] = useState<string>("#e6a825");
  const [newScale, setNewScale] = useState<number>(1.0);
  const [creatingChar, setCreatingChar] = useState<boolean>(false);

  // Import 3D Model state
  const [showImporter, setShowImporter] = useState<boolean>(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importName, setImportName] = useState<string>("");
  const [importRole, setImportRole] = useState<string>("hero");
  const [importAnimeShader, setImportAnimeShader] = useState<boolean>(true);
  const [importingChar, setImportingChar] = useState<boolean>(false);

  const [job, setJob] = useState<RenderJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchAll = async () => {
    try {
      const [hRes, vRes, cRes, voRes] = await Promise.all([
        fetch(`${API_BASE}/api/health`),
        fetch(`${API_BASE}/api/videos`),
        fetch(`${API_BASE}/api/characters`),
        fetch(`${API_BASE}/api/voices`),
      ]);
      if (hRes.ok) setHealth(await hRes.json());
      if (vRes.ok) {
        const data = await vRes.json();
        setVideos(data.videos || []);
        if (!selectedVideoUrl && data.videos?.length > 0) {
          setSelectedVideoUrl(`${API_BASE}/api/videos/${data.videos[0].filename}`);
          setSelectedVideoLabel(data.videos[0].filename);
        }
      }
      if (cRes.ok) {
        const cData = await cRes.json();
        const list: CharacterProfile[] = cData.characters || [];
        setCharacters(list);
        if (list.length > 0 && !list.some((c) => c.character_id === selectedCharId)) {
          setSelectedCharId(list[0].character_id);
        }
      }
      if (voRes.ok) {
        const voData = await voRes.json();
        setVoices(voData.voices || []);
        setVoiceWarning(null);
      } else if (voRes.status === 503) {
        const errData = await voRes.json().catch(() => ({}));
        setVoiceWarning(errData?.detail || "ELEVENLABS_API_KEY not configured.");
      }
      setError(null);
    } catch {
      setError("Cannot reach FastAPI backend at " + API_BASE);
    }
  };

  useEffect(() => {
    const ch = characters.find((c) => c.character_id === selectedCharId);
    setCharVoiceId(ch?.voice_id || "");
  }, [selectedCharId, characters]);

  const handleAssignVoice = async () => {
    if (!selectedCharId || !charVoiceId.trim()) return;
    setSavingVoice(true);
    try {
      const res = await fetch(`${API_BASE}/api/characters/${selectedCharId}/voice`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice_id: charVoiceId.trim() }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      await fetchAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save voice");
    } finally {
      setSavingVoice(false);
    }
  };

  useEffect(() => {
    fetchAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) return;
    const es = new EventSource(`${API_BASE}/api/jobs/${job.job_id}/stream`);
    es.onmessage = (evt) => {
      try {
        const updated: RenderJob = JSON.parse(evt.data);
        setJob(updated);
        if (updated.status === "completed" && updated.result?.video_filename) {
          setSelectedVideoUrl(`${API_BASE}/api/videos/${updated.result.video_filename}`);
          setSelectedVideoLabel(updated.result.video_filename);
          fetchAll();
          es.close();
        } else if (updated.status === "failed" || updated.status === "cancelled") {
          es.close();
        }
      } catch {
        // ignore parse error
      }
    };
    es.onerror = () => {
      es.close();
    };
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.job_id, job?.status]);

  const cancelCurrentJob = async () => {
    if (!job) return;
    await fetch(`${API_BASE}/api/jobs/${job.job_id}/cancel`, { method: "POST" });
  };

  const totalDuration = Math.max(
    4,
    Math.min(30, Math.ceil(actions.reduce((mx, a) => Math.max(mx, a.end), 4)))
  );

  const startRenderScene = async () => {
    setError(null);
    const [w, h] = resolution.split("x").map(Number);
    const bodyPayload: Record<string, unknown> = {
      character_id: selectedCharId,
      environment_id: environmentId,
      duration_seconds: combatDuelMode ? 6 : totalDuration,
      fps,
      width: w,
      height: h,
      actions,
      camera_mode: cameraMode,
      expression,
      lighting_mood: lightingMood,
      anime_style: animeStyle,
      engine: "BLENDER_EEVEE_NEXT",
    };

    if (combatDuelMode) {
      bodyPayload.characters = [
        {
          character_id: selectedCharId,
          role: "hero",
          position: [-1.8, 0.0, 0.0],
          rotation_z: -90,
          actions: [
            { type: "walk", start: 0.0, end: 2.0 },
            { type: "draw_sword", start: 2.0, end: 3.2 },
            { type: "sword_slash", start: 3.2, end: 6.0 },
          ],
          expression,
        },
        {
          character_id: enemyCharId,
          role: "enemy",
          position: [1.8, 0.0, 0.0],
          rotation_z: 90,
          actions: [
            { type: "idle", start: 0.0, end: 2.2 },
            { type: "defend", start: 2.2, end: 4.3 },
            { type: "hit_react", start: 4.3, end: 6.0 },
          ],
          expression: "angry",
        },
      ];
      bodyPayload.camera_cuts = [
        { start: 0.0, end: 2.2, mode: "wide_battle", target_role: "all" },
        { start: 2.2, end: 4.2, mode: "over_shoulder_hero", target_role: "hero" },
        { start: 4.2, end: 6.0, mode: "closeup_clash", target_role: "all" },
      ];
    }

    try {
      const res = await fetch(`${API_BASE}/api/render-scene`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyPayload),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setJob(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start scene render");
    }
  };

  const handleCreateCharacter = async () => {
    if (!newName.trim()) return;
    setCreatingChar(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/characters/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: newName.trim(),
          hair_color: newHair,
          eye_color: newEye,
          jacket_color: newJacket,
          accent_color: newAccent,
          height_scale: newScale,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      await fetchAll();
      if (data.character?.character_id) {
        setSelectedCharId(data.character.character_id);
      }
      setNewName("");
      setShowCreator(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create character");
    } finally {
      setCreatingChar(false);
    }
  };

  const handleImportCharacter = async () => {
    if (!importFile || !importName.trim()) return;
    setImportingChar(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("name", importName.trim());
      fd.append("role", importRole);
      fd.append("apply_anime_shader", importAnimeShader ? "true" : "false");
      const res = await fetch(`${API_BASE}/api/characters/import`, {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      await fetchAll();
      if (data.character?.character_id) {
        setSelectedCharId(data.character.character_id);
      }
      setImportFile(null);
      setImportName("");
      setShowImporter(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import 3D model");
    } finally {
      setImportingChar(false);
    }
  };

  const addAction = () => {
    const lastEnd = actions.length > 0 ? actions[actions.length - 1].end : 0;
    const nextEnd = Math.min(30, lastEnd + 3);
    if (lastEnd >= 30) return;
    setActions([...actions, { type: "walk", start: lastEnd, end: nextEnd }]);
  };

  const removeAction = (idx: number) => {
    if (actions.length <= 1) return;
    setActions(actions.filter((_, i) => i !== idx));
  };

  const updateAction = (idx: number, patch: Partial<ActionStep>) => {
    setActions(actions.map((a, i) => (i === idx ? { ...a, ...patch } : a)));
  };

  const isRendering = job?.status === "queued" || job?.status === "running";

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 px-6 py-8">
      <div className="max-w-7xl mx-auto space-y-8">
        {/* Header */}
        <header className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 border-b border-slate-800 pb-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-rose-500/15 text-rose-300 text-xs font-semibold tracking-wider uppercase mb-2">
              Step 2 • Reusable 3D Anime Character &amp; Action System
            </div>
            <h1 className="text-3xl md:text-4xl font-bold tracking-tight bg-gradient-to-r from-rose-400 via-fuchsia-300 to-cyan-300 bg-clip-text text-transparent">
              ANIME STORYVERSE AI
            </h1>
            <p className="text-slate-400 mt-1 text-sm">
              Blender 4.2 Modular Rigging + Facial Expressions + JSON Scene Assembler + FFmpeg MP4
            </p>
          </div>

          <div className="flex flex-wrap gap-2 text-xs">
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.blender_available
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-red-500/10 border-red-500/30 text-red-300"
              }`}
            >
              Blender: {health?.blender_available ? "Ready" : "Offline"}
            </div>
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.ffmpeg_available
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-red-500/10 border-red-500/30 text-red-300"
              }`}
            >
              FFmpeg: {health?.ffmpeg_available ? "Ready" : "Missing"}
            </div>
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.rhubarb_lipsync_available
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-cyan-500/10 border-cyan-500/30 text-cyan-300"
              }`}
            >
              Lip-Sync: {health?.rhubarb_lipsync_available ? "Rhubarb" : "Amplitude"}
            </div>
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.gemini_api_key_configured
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-amber-500/10 border-amber-500/30 text-amber-300"
              }`}
            >
              Gemini: {health?.gemini_api_key_configured ? "Key Set" : "No Key"}
            </div>
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.elevenlabs_api_key_configured
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-amber-500/10 border-amber-500/30 text-amber-300"
              }`}
            >
              ElevenLabs: {health?.elevenlabs_api_key_configured ? "Key Set" : "No Key"}
            </div>
            <div
              className={`px-2.5 py-1.5 rounded-lg border ${
                health?.queue_backend === "celery_redis"
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-cyan-500/10 border-cyan-500/30 text-cyan-300"
              }`}
            >
              Queue:{" "}
              {health?.queue_backend === "celery_redis"
                ? "Celery + Redis"
                : "Local Thread Fallback"}
            </div>
          </div>
        </header>

        {error && (
          <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
            {error}
          </div>
        )}

        {/* Main Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Video Player + Library */}
          <section className="lg:col-span-2 space-y-6">
            <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-100">
                  Rendered 3D Anime MP4 Output
                </h2>
                {selectedVideoLabel && (
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono text-cyan-300 bg-cyan-500/10 px-2.5 py-1 rounded-md">
                      {selectedVideoLabel}
                    </span>
                    {selectedVideoUrl && (
                      <a
                        href={selectedVideoUrl}
                        download={selectedVideoLabel}
                        className="text-xs px-2.5 py-1 rounded-md bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-600/30"
                      >
                        Download MP4
                      </a>
                    )}
                  </div>
                )}
              </div>

              {selectedVideoUrl ? (
                <div className="rounded-xl overflow-hidden bg-black border border-slate-800 aspect-video">
                  <video
                    key={selectedVideoUrl}
                    src={selectedVideoUrl}
                    controls
                    autoPlay
                    loop
                    playsInline
                    className="w-full h-full object-contain"
                  />
                </div>
              ) : (
                <div className="rounded-xl bg-slate-950 border border-dashed border-slate-800 aspect-video flex flex-col items-center justify-center text-slate-500 text-sm p-6 text-center">
                  <p>No rendered MP4 selected yet.</p>
                  <p className="mt-1 text-xs">
                    Configure a character &amp; action sequence in the Studio and click &ldquo;Render Scene&rdquo;.
                  </p>
                </div>
              )}
            </div>

            {/* Rendered MP4 Library */}
            <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-200">Rendered MP4 Library</h2>
                <button
                  onClick={fetchAll}
                  className="text-xs text-cyan-400 hover:underline cursor-pointer"
                >
                  Refresh
                </button>
              </div>
              {videos.length === 0 ? (
                <p className="text-xs text-slate-500">No MP4 files rendered yet.</p>
              ) : (
                <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-48 overflow-y-auto">
                  {videos.map((v) => (
                    <li key={v.filename}>
                      <button
                        onClick={() => {
                          setSelectedVideoUrl(`${API_BASE}/api/videos/${v.filename}`);
                          setSelectedVideoLabel(v.filename);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-xs border transition cursor-pointer flex items-center justify-between ${
                          selectedVideoLabel === v.filename
                            ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                            : "bg-slate-950 border-slate-800 text-slate-300 hover:border-slate-700"
                        }`}
                      >
                        <span className="font-mono truncate">{v.filename}</span>
                        <span className="text-slate-500 ml-2 shrink-0">
                          {(v.size_bytes / (1024 * 1024)).toFixed(2)} MB
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {/* Character & Action Studio */}
          <aside className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 space-y-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">Character &amp; Action Studio</h2>
              <div className="flex gap-1.5">
                <button
                  onClick={() => {
                    setShowImporter(!showImporter);
                    setShowCreator(false);
                  }}
                  className="text-xs px-2 py-1 rounded-lg bg-fuchsia-500/15 text-fuchsia-300 hover:bg-fuchsia-500/25 cursor-pointer"
                >
                  {showImporter ? "Close" : "Import 3D"}
                </button>
                <button
                  onClick={() => {
                    setShowCreator(!showCreator);
                    setShowImporter(false);
                  }}
                  className="text-xs px-2 py-1 rounded-lg bg-cyan-500/15 text-cyan-300 hover:bg-cyan-500/25 cursor-pointer"
                >
                  {showCreator ? "Close" : "+ New"}
                </button>
              </div>
            </div>

            {showImporter && (
              <div className="bg-slate-950 border border-fuchsia-500/30 rounded-xl p-3.5 space-y-2.5 text-xs">
                <div className="font-semibold text-fuchsia-300">
                  Import 3D Model (.glb / .gltf / .fbx / .obj)
                </div>
                <input
                  type="text"
                  placeholder="Character Name (e.g. Cyber Ronin)"
                  value={importName}
                  onChange={(e) => setImportName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5"
                />
                <div className="flex gap-2">
                  <select
                    value={importRole}
                    onChange={(e) => setImportRole(e.target.value)}
                    className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5"
                  >
                    <option value="hero">Hero</option>
                    <option value="enemy">Enemy</option>
                    <option value="prop">Prop</option>
                  </select>
                  <input
                    type="file"
                    accept=".glb,.gltf,.fbx,.obj"
                    onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                    className="flex-1 text-[11px] text-slate-300"
                  />
                </div>
                <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={importAnimeShader}
                    onChange={(e) => setImportAnimeShader(e.target.checked)}
                  />
                  Apply Anime Cel-Shader &amp; Outlines
                </label>
                <button
                  onClick={handleImportCharacter}
                  disabled={importingChar || !importFile || !importName.trim()}
                  className="w-full py-2 rounded-lg bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-50 font-semibold cursor-pointer"
                >
                  {importingChar ? "Importing in Blender..." : "Import & Normalize Asset"}
                </button>
              </div>
            )}

            {showCreator && (
              <div className="bg-slate-950 border border-cyan-500/30 rounded-xl p-3.5 space-y-3 text-xs">
                <div className="font-semibold text-cyan-300">Create Customized Character</div>
                <input
                  type="text"
                  placeholder="Character Name (e.g. Akira Shadow)"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5"
                />
                <div className="grid grid-cols-2 gap-2">
                  <label className="flex items-center justify-between bg-slate-900 px-2 py-1 rounded border border-slate-800">
                    <span>Hair</span>
                    <input type="color" value={newHair} onChange={(e) => setNewHair(e.target.value)} />
                  </label>
                  <label className="flex items-center justify-between bg-slate-900 px-2 py-1 rounded border border-slate-800">
                    <span>Eyes</span>
                    <input type="color" value={newEye} onChange={(e) => setNewEye(e.target.value)} />
                  </label>
                  <label className="flex items-center justify-between bg-slate-900 px-2 py-1 rounded border border-slate-800">
                    <span>Jacket</span>
                    <input type="color" value={newJacket} onChange={(e) => setNewJacket(e.target.value)} />
                  </label>
                  <label className="flex items-center justify-between bg-slate-900 px-2 py-1 rounded border border-slate-800">
                    <span>Accent</span>
                    <input type="color" value={newAccent} onChange={(e) => setNewAccent(e.target.value)} />
                  </label>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">
                    Height Scale: {newScale.toFixed(2)}x
                  </label>
                  <input
                    type="range"
                    min={0.85}
                    max={1.2}
                    step={0.01}
                    value={newScale}
                    onChange={(e) => setNewScale(Number(e.target.value))}
                    className="w-full accent-cyan-400"
                  />
                </div>
                <button
                  onClick={handleCreateCharacter}
                  disabled={creatingChar || !newName.trim()}
                  className="w-full py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 font-semibold cursor-pointer"
                >
                  {creatingChar ? "Generating .blend Asset..." : "Save Character Asset"}
                </button>
              </div>
            )}

            {/* Saved Character Selector */}
            <div className="space-y-1.5 text-xs">
              <label className="block text-slate-400">Saved Character Asset</label>
              <select
                value={selectedCharId}
                onChange={(e) => setSelectedCharId(e.target.value)}
                disabled={isRendering}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2"
              >
                {characters.map((c) => (
                  <option key={c.character_id} value={c.character_id}>
                    {c.name} ({c.character_id})
                  </option>
                ))}
              </select>
              {(() => {
                const active = characters.find((c) => c.character_id === selectedCharId);
                if (!active) return null;
                const isRigged = active.source !== "imported" || active.has_armature;
                return (
                  <div className="flex flex-wrap gap-1.5 pt-1 text-[10px]">
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                      {active.source === "imported" ? "Imported 3D" : "Procedural Rig"}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded ${
                        isRigged
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {isRigged ? "Rigged" : "Static / Prop"}
                    </span>
                    {active.has_shape_keys && (
                      <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300">
                        Shape Keys
                      </span>
                    )}
                  </div>
                );
              })()}
            </div>

            {/* Persistent Character Voice Assignment */}
            <div className="space-y-1.5 text-xs">
              <label className="block text-slate-400">Character Voice (ElevenLabs)</label>
              <div className="flex gap-1.5">
                {voices.length > 0 ? (
                  <select
                    value={charVoiceId}
                    onChange={(e) => setCharVoiceId(e.target.value)}
                    className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5"
                  >
                    <option value="">-- Select Voice --</option>
                    {voices.map((v) => (
                      <option key={v.voice_id} value={v.voice_id}>
                        {v.name} ({v.voice_id.slice(0, 8)}...)
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    value={charVoiceId}
                    onChange={(e) => setCharVoiceId(e.target.value)}
                    placeholder="Enter ElevenLabs voice_id"
                    className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5"
                  />
                )}
                <button
                  onClick={handleAssignVoice}
                  disabled={savingVoice || !charVoiceId.trim()}
                  className="px-2.5 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 font-semibold cursor-pointer"
                >
                  {savingVoice ? "..." : "Save"}
                </button>
              </div>
              {voiceWarning && (
                <p className="text-[11px] text-amber-300">{voiceWarning}</p>
              )}
            </div>

            {/* Expression & Camera Mode */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Facial Expression</label>
                <select
                  value={expression}
                  onChange={(e) => setExpression(e.target.value)}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 capitalize"
                >
                  {EXPRESSIONS.map((ex) => (
                    <option key={ex} value={ex}>
                      {ex}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Camera Mode</label>
                <select
                  value={cameraMode}
                  onChange={(e) => setCameraMode(e.target.value)}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2"
                >
                  {CAMERA_MODES.map((cm) => (
                    <option key={cm.id} value={cm.id}>
                      {cm.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Action Sequence Builder */}
            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">
                  Action Sequence ({totalDuration}s • {totalDuration * fps} frames)
                </span>
                <button
                  onClick={addAction}
                  disabled={isRendering}
                  className="text-rose-300 hover:underline cursor-pointer"
                >
                  + Add Action
                </button>
              </div>

              <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
                {actions.map((act, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-1.5 bg-slate-950 border border-slate-800 rounded-lg p-2"
                  >
                    <select
                      value={act.type}
                      onChange={(e) => updateAction(idx, { type: e.target.value })}
                      disabled={isRendering}
                      className="bg-slate-900 border border-slate-700 rounded px-1.5 py-1 flex-1"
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
                      min="0"
                      max="29"
                      value={act.start}
                      onChange={(e) => updateAction(idx, { start: Number(e.target.value) })}
                      className="w-14 bg-slate-900 border border-slate-700 rounded px-1.5 py-1 text-center"
                      title="Start (s)"
                    />
                    <span className="text-slate-500">–</span>
                    <input
                      type="number"
                      step="0.5"
                      min="0.5"
                      max="30"
                      value={act.end}
                      onChange={(e) => updateAction(idx, { end: Number(e.target.value) })}
                      className="w-14 bg-slate-900 border border-slate-700 rounded px-1.5 py-1 text-center"
                      title="End (s)"
                    />
                    <button
                      onClick={() => removeAction(idx)}
                      disabled={isRendering || actions.length <= 1}
                      className="text-slate-500 hover:text-red-400 px-1 cursor-pointer disabled:opacity-30"
                      title="Remove"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* FPS & Resolution */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">FPS</label>
                <select
                  value={fps}
                  onChange={(e) => setFps(Number(e.target.value))}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2"
                >
                  <option value={24}>24 fps</option>
                  <option value={30}>30 fps</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Resolution</label>
                <select
                  value={resolution}
                  onChange={(e) => setResolution(e.target.value as "960x540" | "1280x720")}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2"
                >
                  <option value="960x540">960×540</option>
                  <option value="1280x720">1280×720</option>
                </select>
              </div>
            </div>

            {/* Environment, Lighting Mood & Anime Style */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Environment</label>
                <select
                  value={environmentId}
                  onChange={(e) => setEnvironmentId(e.target.value)}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2"
                >
                  <option value="japanese_garden">Japanese Garden</option>
                  <option value="palace_gate">Palace Gate</option>
                  <option value="mountain_temple">Mountain Temple</option>
                  <option value="night_battlefield">Night Battlefield</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Lighting Mood</label>
                <select
                  value={lightingMood}
                  onChange={(e) => setLightingMood(e.target.value)}
                  disabled={isRendering}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2"
                >
                  <option value="day_bright">Day Bright</option>
                  <option value="sunset_golden">Sunset Golden</option>
                  <option value="night_dramatic">Night Dramatic</option>
                  <option value="battle_storm">Battle Storm</option>
                </select>
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-cyan-300 cursor-pointer">
              <input
                type="checkbox"
                checked={animeStyle}
                onChange={(e) => setAnimeStyle(e.target.checked)}
              />
              Stylized Anime Cel-Shader, Outlines &amp; Bloom
            </label>

            {/* Multi-Character Combat Duel Mode */}
            <div className="bg-slate-950 border border-rose-500/25 rounded-xl p-3 space-y-2 text-xs">
              <label className="flex items-center gap-2 font-semibold text-rose-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={combatDuelMode}
                  onChange={(e) => setCombatDuelMode(e.target.checked)}
                />
                2-Character Combat Duel + Camera Cuts
              </label>
              {combatDuelMode && (
                <div className="space-y-1.5 pt-1">
                  <label className="block text-slate-400">Opponent (Enemy)</label>
                  <select
                    value={enemyCharId}
                    onChange={(e) => setEnemyCharId(e.target.value)}
                    disabled={isRendering}
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5"
                  >
                    {characters.map((c) => (
                      <option key={c.character_id} value={c.character_id}>
                        {c.name} ({c.character_id})
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-slate-500">
                    6s duel: Hero (walk → draw_sword → sword_slash) vs Enemy (idle → defend → hit_react) with 3 camera cuts.
                  </p>
                </div>
              )}
            </div>

            <button
              onClick={startRenderScene}
              disabled={isRendering || !selectedCharId}
              className="w-full py-3 px-4 rounded-xl font-semibold text-sm bg-gradient-to-r from-rose-600 to-fuchsia-600 hover:from-rose-500 hover:to-fuchsia-500 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
            >
              {isRendering ? "Rendering Scene in Blender..." : "Render Scene"}
            </button>

            {job && (
              <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-2">
                <div className="flex justify-between items-center text-xs">
                  <span className="text-slate-300 capitalize">
                    {job.stage || job.status}
                    {job.elapsed_seconds !== undefined ? ` • ${job.elapsed_seconds}s` : ""}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="text-cyan-300 font-mono">{job.progress}%</span>
                    {(job.status === "queued" || job.status === "running") && (
                      <button
                        onClick={cancelCurrentJob}
                        className="px-2 py-0.5 rounded bg-amber-600/20 text-amber-300 border border-amber-500/30 text-[10px] cursor-pointer"
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </div>
                <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-rose-500 to-cyan-400 transition-all duration-300"
                    style={{ width: `${job.progress}%` }}
                  />
                </div>
                <p className="text-xs text-slate-400 break-words">{job.message}</p>
              </div>
            )}
          </aside>
        </div>

        {/* Step 8: Production Render Queue */}
        <RenderQueue
          apiBase={API_BASE}
          onVideoReady={(url, label) => {
            setSelectedVideoUrl(url);
            setSelectedVideoLabel(label);
          }}
        />

        {/* Step 3 & 4: AI Story Studio, Voice & Movie Assembly */}
        <StoryStudio
          apiBase={API_BASE}
          characters={characters}
          onVideoReady={(filename) => {
            setSelectedVideoUrl(`${API_BASE}/api/videos/${filename}`);
            setSelectedVideoLabel(filename);
            fetchAll();
          }}
          onMovieReady={(movieUrl, filename) => {
            setSelectedVideoUrl(`${API_BASE}${movieUrl}`);
            setSelectedVideoLabel(filename);
            fetchAll();
          }}
        />
      </div>
    </main>
  );
}
