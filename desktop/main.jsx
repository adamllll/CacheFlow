import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Activity,
  Sun,
  Moon,
  AlertTriangle,
  Check,
  CheckCircle2,
  Download,
  EyeOff,
  Film,
  FolderOpen,
  Grid,
  HardDrive,
  Info,
  Layers,
  List,
  Pause,
  Play,
  Radio,
  RefreshCw,
  RotateCcw,
  Scissors,
  Search,
  ShieldCheck,
  SkipBack,
  SkipForward,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import {createRoot} from 'react-dom/client';
import {pyInvoke} from 'tauri-plugin-pytauri-api';
import {getCurrentWindow} from '@tauri-apps/api/window';
import {open} from '@tauri-apps/plugin-dialog';
import './style.css';
import './desktop.css';

/* ============================================================
   Utilities
   ============================================================ */
function formatTime(sec) {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

function formatMB(mb) {
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`;
  return `${mb.toFixed(1)} MB`;
}

function computeVideoStats(video) {
  let cachedSec = 0;
  const activeGaps = [];
  const allGaps = [];

  video.segments.forEach((seg) => {
    const dur = seg.end - seg.start;
    if (seg.type === 'cached' || seg.status === 'patched') {
      cachedSec += dur;
    } else {
      allGaps.push(seg);
      if (seg.status !== 'patched') {
        activeGaps.push(seg);
      }
    }
  });

  // Merge contiguous cached/patched spans into playable clips
  const playableClips = [];
  video.segments.forEach((seg) => {
    const isPlayable = seg.type === 'cached' || seg.status === 'patched';
    if (!isPlayable) return;
    const prev = playableClips[playableClips.length - 1];
    if (prev && Math.abs(prev.end - seg.start) < 0.01) {
      prev.end = seg.end;
      prev.sizeMB = +(prev.sizeMB + seg.sizeMB).toFixed(1);
    } else {
      playableClips.push({
        id: `clip-${seg.id}`,
        start: seg.start,
        end: seg.end,
        sizeMB: seg.sizeMB,
      });
    }
  });

  const coverage = Math.min(100, (cachedSec / video.duration) * 100);
  const isWatching = activeGaps.some((g) => g.status === 'watching');

  let state = 'incomplete';
  if (video.exported) {
    state = 'exported';
  } else if (video.complete && activeGaps.length === 0) {
    state = 'complete';
  } else if (isWatching) {
    state = 'watching';
  }

  return {
    cachedSec,
    cachedMB: video.cachedMB,
    coverage,
    activeGaps,
    allGaps,
    playableClips,
    state,
    isWatching,
  };
}

async function call(action, payload = {}) {
  const {result} = await pyInvoke('library_call',{action,...payload});
  return result;
}
const busy = task => ['watching','running'].includes(task.status);

export default function App() {
  const [videos, setVideos] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [checkedIds, setCheckedIds] = useState([]);

  // Filters, search, view
  const [filter, setFilter] = useState('all'); // all | complete | incomplete | exported
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('time'); // time | size | coverage | duration
  const [viewMode, setViewMode] = useState('list');
  const [dark, setDark] = useState(localStorage.getItem('appearance') === 'dark');

  // Source & output settings
  const [exportFormat, setExportFormat] = useState('MP4');
  const [scanning, setScanning] = useState(false);
  const [scanPct, setScanPct] = useState(0);

  // Player state
  const [currentTime, setCurrentTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);

  // Inspector detail state
  const [detailTab, setDetailTab] = useState('gaps'); // gaps | clips | meta
  const [focusedGapId, setFocusedGapId] = useState(null);
  const [selectedClipIds, setSelectedClipIds] = useState({});

  // Task drawer & toast
  const [tasks, setTasks] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [toast, setToast] = useState(null);

  const timelineRef = useRef(null);
  const toastTimerRef = useRef(null);

  const showToast = (msg, tone = 'info') => {
    setToast({ msg, tone });
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToast(null), 2600);
  };

  const [demo, setDemo] = useState(true);
  const [about, setAbout] = useState(false);
  const [version, setVersion] = useState('');
  const [updating, setUpdating] = useState(false);
  const [update, setUpdate] = useState(null);
  const [hidden, setHidden] = useState(false);
  const [privacy, setPrivacy] = useState(null);
  const [generation, setGeneration] = useState(0);
  const [photos, setPhotos] = useState({});
  const [source, setSource] = useState('');
  const [destination, setDestination] = useState('');
  const [menu, setMenu] = useState(null);
  const [prompt, setPrompt] = useState(null);
  const [warning, setWarning] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [showFile, setShowFile] = useState(false);
  const [seek, setSeek] = useState(0);
  const [videoURL, setVideoURL] = useState('');
  const [loadingClip, setLoadingClip] = useState(false);
  const [requestClip, setRequestClip] = useState(false);
  const player = useRef(null);
  const lastScan = useRef(0);
  const tasksRef = useRef([]);

  async function handleRescan(action = 'scan', folder, options = {}) {
    const id = ++lastScan.current;
    setScanning(true);
    setScanPct(35);
    try {
      const result = await call(action, {folder,...options});
      if (id !== lastScan.current) return;
      setGeneration(result.generation);
      setDemo(result.demo);
      setHidden(Boolean(result.hidden));
      setSource(result.source);
      setDestination(result.destination);
      setWarning(result.warning);
      setVideos(result.videos);
      setCheckedIds(prev => prev.filter(tag => result.videos.some(v => v.id === tag)));
      setActiveId(prev => result.videos.some(v => v.id === prev) ? prev : result.videos[0]?.id);
      setSelectedClipIds({});
      setScanPct(100);
      setScanning(false);
      setPhotos({});
      for (const item of result.videos) {
        if (id !== lastScan.current) break;
        try {
          const image = await call('thumb', {generation:result.generation, ids:[item.id]});
          if (id === lastScan.current && image) setPhotos(prev => ({...prev,[item.id]:image}));
        } catch { /* Missing headers can still be collected by a job. */ }
      }
    } catch (e) {
      setWarning(String(e));
    } finally {
      if (id === lastScan.current) { setScanning(false); setScanPct(0); }
    }
  }

  function changeMode() {
    setDrawerOpen(false);
    setPlaying(false);
    setRequestClip(false);
    setVideos([]);
    setPhotos({});
    setSource('');
    setDestination('');
    setActiveId(null);
    setMenu(null);
    setToast(null);
    setTasks([]);
    tasksRef.current = [];
    setCheckedIds([]);
    setFilter('all');
    setSearch('');
    handleRescan('mode', undefined, {demo:!demo});
  }

  async function syncTasks() {
    const rows = await call('tasks');
    const justFinished = rows.some(job => !busy(job) &&
      !tasksRef.current.some(t => t.id === job.id && t.status === job.status));
    tasksRef.current = rows;
    setTasks(rows);
    if (justFinished) handleRescan();
  }

  async function checkUpdate() {
    setUpdating(true);
    try {
      setUpdate(await call('check_update'));
    } catch (error) {
      setUpdate({message: String(error)});
    } finally {
      setUpdating(false);
    }
  }

  useEffect(() => {
    handleRescan();
    call('about').then(data => setVersion(data.version)).catch(error => showToast(String(error)));
    const keydown = event => {
      if (event.key === 'F5') { event.preventDefault(); handleRescan(); }
      if (event.key === 'Escape') { setMenu(null); setDrawerOpen(false); setPrompt(null); setPrivacy(null); setAbout(false); }
    };
    window.addEventListener('keydown', keydown);
    const unlisten = getCurrentWindow().onCloseRequested(async e => {
      if (!tasksRef.current.some(busy)) return;
      e.preventDefault();
      if (window.confirm('关闭会停止任务并清理尚未完成的临时分片。确定退出？')) {
        await getCurrentWindow().destroy();
      }
    });
    return () => {
      window.removeEventListener('keydown', keydown);
      unlisten.then(fn => fn());
    };
  }, []);

  useEffect(() => {
    if (!tasks.some(busy)) return;
    const timer = setTimeout(() => syncTasks().catch(e => showToast(String(e))), 1100);
    return () => clearTimeout(timer);
  }, [tasks]);

  useEffect(() => {
    localStorage.setItem('appearance',dark ? 'dark' : 'light');
  }, [dark]);

  const enrichedVideos = useMemo(() => videos.map(original => {
    const job = tasks.find(t => t.videoId === original.id && busy(t));
    const segments = (job?.segments?.length ? job.segments : original.segments).map(s => {
      if (s.type !== 'gap' || job?.status !== 'watching') return s;
      const previous = original.segments.find(p=>p.type==='gap' && p.start <= s.start && p.end >= s.end);
      const fillPct = previous ? Math.max(0, Math.round(100*(1-s.sizeMB/previous.sizeMB))) : 0;
      return {...s, status:'watching', fillPct};
    });
    const video = {...original,segments,cachedMB:job?.cachedMB ?? original.cachedMB};
    return {...video,stats:computeVideoStats(video)};
  }), [videos,tasks]);

  const activeVideo = enrichedVideos.find(v => v.id === activeId) || enrichedVideos[0];

  function jump(seconds, play = false) {
    const t = Math.max(0, seconds);
    setPlaying(play);
    setRequestClip(play);
    setSeek(t);
    setCurrentTime(t);
  }

  function handleSelectVideo(video, play = false) {
    setActiveId(video.id);
    setShowFile(Boolean(video.exported));
    setFocusedGapId(video.stats.activeGaps[0]?.id || null);
    setDetailTab(video.stats.activeGaps.length ? 'gaps' : 'meta');
    jump(0, play);
  }

  useEffect(() => {
    jump(0);
    setShowFile(Boolean(activeVideo?.exported));
    setFocusedGapId(activeVideo?.stats.activeGaps[0]?.id || null);
  }, [generation]);

  async function choose(action) {
    try {
      const folder = await open({directory:true,multiple:false,defaultPath:action==='source'?source:destination});
      if (folder) {
        setFilter('all');
        setCheckedIds([]);
        await handleRescan(action,folder);
      }
    } catch(e) { showToast(String(e)); }
  }

  async function enqueueExport(targets, partial = false) {
    const ids = targets.map(v=>v.id);
    if (!ids.length) return;
    try {
      const started = await call('start', {ids, generation, format:exportFormat,
        clips:partial ? chosenClips.map(c=>c.id.slice(5)) : []});
      if (!started) return showToast('已在任务中或当前目录已存在对应文件');
      await syncTasks();
      setDrawerOpen(true);
    } catch(e) { showToast(String(e)); }
  }

  function startWatchGap(video) {
    if (video.exported) return showToast('此视频已有完整文件，双击可直接播放');
    enqueueExport([video]);
  }

  function handleBatchWatch() {
    const targets = checkedVideos.filter(v=>!v.exported && !v.complete);
    if (targets.length) enqueueExport(targets);
    else showToast('所选视频无需补片');
  }

  function askDelete(items, action) {
    const targets = items.filter(v=>action==='cache'?v.hasCache:v.exported);
    if (!targets.length) return showToast('所选项目没有可删除的对应文件');
    setPrompt({targets, action, generation});
    setMenu(null);
  }

  async function remove() {
    setDeleting(true);
    try {
      await call(prompt.action, {ids:prompt.targets.map(v=>v.id), generation:prompt.generation});
      setCheckedIds([]);
    } catch(e) { showToast(String(e)); }
    finally {
      setPrompt(null);
      setDeleting(false);
      handleRescan();
    }
  }

  function reveal(video) {
    call(video?.exported ? 'locate' : 'folder', {ids:video?[video.id]:[], generation})
      .catch(e=>showToast(String(e)));
  }

  function context(e, video) {
    e.preventDefault();
    let items = checkedVideos;
    if (video && !checkedIds.includes(video.id)) {
      items = [video];
      setCheckedIds([video.id]);
    }
    setMenu({x:Math.min(e.clientX,window.innerWidth-220),y:Math.min(e.clientY,window.innerHeight-275), video,items});
  }

  // Ensure selected clips default to all checked for activeVideo
  const activeClipSelection = useMemo(() => {
    if (!activeVideo) return {};
    const stored = selectedClipIds[activeVideo.id];
    if (stored) return stored;
    const init = {};
    activeVideo.stats.playableClips.forEach((c) => {
      init[c.id] = true;
    });
    return init;
  }, [activeVideo, selectedClipIds]);

  // Determine segment under playhead
  const currentSegment = useMemo(() => {
    if (!activeVideo) return null;
    return (
      activeVideo.segments.find(
        (s) => currentTime >= s.start && currentTime < s.end
      ) || activeVideo.segments[0]
    );
  }, [activeVideo, currentTime]);

  const isPlayheadInGap = !showFile &&
    currentSegment &&
    currentSegment.type === 'gap' &&
    currentSegment.status !== 'patched';

  // Counts for filter pills
  const counts = useMemo(() => {
    let complete = 0;
    let incomplete = 0;
    let exported = 0;
    enrichedVideos.forEach((v) => {
      if (v.stats.state === 'exported') exported += 1;
      if (v.stats.state === 'complete') complete += 1;
      if (v.stats.activeGaps.length || v.stats.state === 'incomplete' || v.stats.state === 'watching') incomplete += 1;
    });
    return { all: enrichedVideos.length, complete, incomplete, exported };
  }, [enrichedVideos]);

  // Filtered & sorted list
  const visibleVideos = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = enrichedVideos.filter((v) => {
      if (filter === 'complete' && v.stats.state !== 'complete') return false;
      if (
        filter === 'incomplete' && !v.stats.activeGaps.length &&
        v.stats.state !== 'incomplete' &&
        v.stats.state !== 'watching'
      )
        return false;
      if (filter === 'exported' && v.stats.state !== 'exported') return false;
      if (q) {
        const hay = `${v.title} ${v.id} ${v.resShort} ${v.codec}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'size') return b.totalMB - a.totalMB;
      if (sortBy === 'coverage') return a.stats.coverage - b.stats.coverage;
      if (sortBy === 'duration') return b.duration - a.duration;
      return b.updatedTs - a.updatedTs;
    });
  }, [enrichedVideos, filter, search, sortBy]);

  useEffect(() => {
    let expired = false;
    let url = '';
    setVideoURL('');
    setLoadingClip(false);
    if (!activeVideo || !activeId || isPlayheadInGap || !requestClip || seek >= activeVideo.duration) return;
    setLoadingClip(true);
    pyInvoke('preview_clip', {ids:[activeId],generation,start:seek}).then(data => {
      if (expired) return;
      url = URL.createObjectURL(new Blob([data],{type:'video/mp4'}));
      setVideoURL(url);
    }).catch(err => {
      if (!expired) { setPlaying(false); setRequestClip(false); showToast(String(err)); }
    }).finally(() => { if (!expired) setLoadingClip(false); });
    return () => { expired = true; if (url) URL.revokeObjectURL(url); };
  }, [seek,activeId,generation,requestClip,isPlayheadInGap]);

  useEffect(() => {
    const node = player.current;
    if (!node || !videoURL) return;
    node.playbackRate = playbackRate;
    node.muted = muted;
    if (playing) node.play().catch(e=>{ if (e.name !== 'AbortError') {
      setPlaying(false);
      showToast('内嵌播放器无法解码此预览，请打开导出文件');
    }});
    else node.pause();
  }, [videoURL,playing,playbackRate,muted]);

  function playPause() {
    if (videoURL) {
      setPlaying(!playing);
    } else if (loadingClip) {
      jump(currentTime);
    } else {
      jump(currentTime >= activeVideo.duration-.15 ? 0 : currentTime,true);
    }
  }

  function continueClip() {
    const end = seek + player.current.currentTime;
    if (end < seek+.1 || end >= activeVideo.duration-.2) {
      jump(0);
    } else if (!showFile && currentSegment?.end-end < .5 && currentSegment?.end < activeVideo.duration) {
      jump(currentSegment.end+.01);
    } else {
      jump(end,true);
    }
  }

  useEffect(() => {
    const visible = new Set(visibleVideos.map(v=>v.id));
    setCheckedIds(prev => prev.filter(id=>visible.has(id)));
    if (visibleVideos.length && !visible.has(activeId)) handleSelectVideo(visibleVideos[0]);
  }, [filter,search,sortBy,visibleVideos.map(v=>v.id).join()]);

  useEffect(() => {
    function shortcuts(event) {
      if (event.target.tagName === 'INPUT' || prompt || privacy || about) return;
      if (event.ctrlKey && event.key.toLowerCase() === 'a') {
        event.preventDefault();
        handleSelectAllVisible();
      }
      if (event.key === 'Delete' && checkedIds.length) {
        setMenu({x:20,y:window.innerHeight-230,items:checkedVideos});
      }
    }
    window.addEventListener('keydown',shortcuts);
    return () => window.removeEventListener('keydown',shortcuts);
  });

  const toggleCheck = (id, e) => {
    if (e) e.stopPropagation();
    setCheckedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleSelectAllVisible = () => {
    const visibleIds = visibleVideos.map((v) => v.id);
    const allSelected =
      visibleIds.length > 0 && visibleIds.every((id) => checkedIds.includes(id));
    if (allSelected) {
      setCheckedIds((prev) => prev.filter((id) => !visibleIds.includes(id)));
    } else {
      setCheckedIds((prev) => Array.from(new Set([...prev, ...visibleIds])));
    }
  };

  const seekToGap = (gap) => {
    setFocusedGapId(gap.id);
    setShowFile(false);
    jump(gap.start + Math.min(2, (gap.end - gap.start) * 0.2));
  };

  const jumpToNextGap = () => {
    if (!activeVideo || activeVideo.stats.activeGaps.length === 0) return;
    const next =
      activeVideo.stats.activeGaps.find((g) => g.start > currentTime + 1) ||
      activeVideo.stats.activeGaps[0];
    seekToGap(next);
  };

  const jumpAfterCurrentGap = () => {
    if (!activeVideo || !currentSegment) return;
    const nextPlayable = activeVideo.segments.find(
      (s) => s.start >= currentSegment.end && (s.type === 'cached' || s.status === 'patched')
    );
    if (nextPlayable) {
      jump(nextPlayable.start+.1,true);
    } else {
      jump(0,true);
    }
  };

  const handleTimelineClick = (e) => {
    if (!timelineRef.current || !activeVideo) return;
    const rect = timelineRef.current.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const targetSec = ratio * activeVideo.duration;
    jump(targetSec,playing);
    const seg = activeVideo.segments.find(
      (s) => targetSec >= s.start && targetSec <= s.end
    );
    if (!showFile && seg && seg.type === 'gap') {
      setFocusedGapId(seg.id);
      setPlaying(false);
    }
  };

  const toggleClipSelect = (clipId) => {
    if (!activeVideo) return;
    setSelectedClipIds((prev) => ({
      ...prev,
      [activeVideo.id]: {
        ...activeClipSelection,
        [clipId]: !activeClipSelection[clipId],
      },
    }));
  };

  // Summary metrics
  const exportable = enrichedVideos.filter(v=>checkedIds.includes(v.id) &&
    !v.path.toLowerCase().endsWith('.'+exportFormat.toLowerCase()) &&
    !tasks.some(t=>t.videoId===v.id && busy(t)));
  const activeTaskCount = tasks.filter(
    (t) => t.status === 'running' || t.status === 'watching'
  ).length;

  const checkedVideos = useMemo(
    () => enrichedVideos.filter((v) => checkedIds.includes(v.id)),
    [enrichedVideos, checkedIds]
  );

  const checkedTotalMB = useMemo(
    () => checkedVideos.reduce((acc, v) => acc + v.stats.cachedMB, 0),
    [checkedVideos]
  );

  const exportedRatio = useMemo(() => {
    if (enrichedVideos.length === 0) return 0;
    return (counts.exported / enrichedVideos.length) * 100;
  }, [enrichedVideos.length, counts.exported]);

  const chosenClips = useMemo(() => {
    if (!activeVideo) return [];
    return activeVideo.stats.playableClips.filter((c) => activeClipSelection[c.id]);
  }, [activeVideo, activeClipSelection]);

  const chosenClipsDur = chosenClips.reduce((acc, c) => acc + (c.end - c.start), 0);

  return (
    <div data-theme={dark ? "dark" : "light"} className={`cf-app ${checkedIds.length > 0 ? 'cf-has-selection' : ''}`}>
      {/* ==================== Top Application Bar ==================== */}
      <header className="cf-topbar">
        <div className="cf-brand">
          <div className="cf-logo" aria-hidden="true">
            <Layers size={21} strokeWidth={2.4} />
          </div>
          <span className="cf-brand-name">CacheFlow</span>
          <button type="button" className="cf-mode" disabled={scanning || activeTaskCount>0 || deleting}
            title={demo?'切换到个人库':'切换到展示模式'} onClick={()=>demo ? setPrivacy('personal') : changeMode()}>
            {demo?'展示模式':'个人库'} ⇄
          </button>

        </div>

        <div className="cf-filter-group" role="tablist" aria-label="状态筛选">
          {[
            { key: 'all', label: '全部', count: counts.all },
            { key: 'incomplete', label: '缺片', count: counts.incomplete },
            { key: 'complete', label: '可导出', count: counts.complete },
            { key: 'exported', label: '已导出', count: counts.exported },
          ].map((item) => (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={filter === item.key}
              className={`cf-filter-pill ${filter === item.key ? 'active' : ''}`}
              onClick={() => setFilter(item.key)}
            >
              <span>{item.label}</span>
              <span className="cf-filter-count mono">{item.count}</span>
            </button>
          ))}
        </div>

        <div className="cf-topbar-actions">
          <button type="button" className="cf-btn cf-btn-ghost cf-btn-icon" title="关于与检查更新"
            aria-label="关于与检查更新" onClick={()=>setAbout(true)}><Info size={16}/></button>
          <button type="button" className="cf-btn cf-btn-ghost cf-btn-icon"
            aria-label={dark ? "切换浅色" : "切换深色"} title={dark ? "切换浅色" : "切换深色"}
            onClick={() => setDark(value => !value)}>
            {dark ? <Sun size={16} /> : <Moon size={16} />}
          </button>

          <button
            type="button"
            className={`cf-btn cf-task-trigger ${activeTaskCount > 0 ? 'has-active' : ''}`}
            onClick={() => setDrawerOpen((v) => !v)}
          >
            {activeTaskCount > 0 ? (
              <span className="cf-task-dot" />
            ) : (
              <Activity size={13} />
            )}
            <span>
              任务{activeTaskCount > 0 ? ` · ${activeTaskCount} 进行中` : ` (${tasks.length})`}
            </span>
          </button>
        </div>

        <div
          className="cf-scan-bar"
          style={{ transform: `scaleX(${scanPct / 100})`, opacity: scanning ? 1 : 0 }}
        />
      </header>

      {/* ==================== Main Workspace ==================== */}
      <main className="cf-workspace">
        {/* ---------- Left Pane: Video Library ---------- */}
        <section className="cf-library" aria-label="视频缓存库">
          <div className="cf-lib-toolbar">
            <div className="cf-toolbar-row">
              <div className="cf-source-bar">
                <button
                  type="button"
                  className="cf-source-pill"
                  title={demo?"独立风景样片，缺片分布为演示数据":"选择 Telegram 缓存目录"}
                  disabled={demo || activeTaskCount>0 || scanning || deleting}
                  onClick={() => choose('source')}
                >
                  <HardDrive size={13} />
                  <span className="cf-source-label">缓存源</span>
                  <span className="cf-source-path mono">{source}</span>
                </button>

                <button
                  type="button"
                  className="cf-btn"
                  onClick={() => handleRescan()}
                  disabled={scanning || deleting}
                  title="重新扫描 media_cache (F5)"
                >
                  <RefreshCw size={13} className={scanning ? 'cf-spin' : ''} />
                  <span>{scanning ? '扫描中' : '重扫'}</span>
                </button>
              </div>

              <div className="cf-segmented" role="group" aria-label="视图切换">
                <button
                  type="button"
                  className={`cf-seg-btn ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="缩略图网格"
                >
                  <Grid size={12} />
                </button>
                <button
                  type="button"
                  className={`cf-seg-btn ${viewMode === 'list' ? 'active' : ''}`}
                  onClick={() => setViewMode('list')}
                  title="紧凑列表"
                >
                  <List size={12} />
                </button>
              </div>
            </div>

            <div className="cf-toolbar-row">
              <div className="cf-lib-controls">
                <div className="cf-search-box">
                  <Search size={13} className="cf-search-icon" />
                  <input
                    type="text"
                    className="cf-search-input"
                    placeholder="搜索名称、缓存 ID 或编码..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                  {search && (
                    <button
                      type="button"
                      className="cf-search-clear"
                      onClick={() => setSearch('')}
                      aria-label="清空搜索"
                    >
                      <X size={12} />
                    </button>
                  )}
                </div>

                <select
                  className="cf-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  aria-label="排序方式"
                >
                  <option value="time">按写入时间</option>
                  <option value="coverage">缺片优先</option>
                  <option value="size">按文件大小</option>
                  <option value="duration">按视频时长</option>
                </select>

                <button
                  type="button"
                  className="cf-btn"
                  onClick={handleSelectAllVisible}
                >
                  {visibleVideos.length > 0 &&
                  visibleVideos.every((v) => checkedIds.includes(v.id))
                    ? '取消全选'
                    : '全选'}
                </button>
              </div>
            </div>
          </div>

          {!demo && hidden && <button className="cf-btn cf-btn-ghost" onClick={()=>setPrivacy('restore')}
            disabled={scanning || activeTaskCount>0}>恢复已隐藏记录</button>}
          <div className="cf-lib-scroll">
            {visibleVideos.length === 0 ? (
              <div className="cf-empty">
                <Film size={24} />
                <div>没有匹配当前筛选条件的视频缓存</div>
                <button
                  type="button"
                  className="cf-btn"
                  onClick={() => {
                    setFilter('all');
                    setSearch('');
                  }}
                >
                  重置筛选
                </button>
              </div>
            ) : viewMode === 'grid' ? (
              <div className="cf-grid">
                {visibleVideos.map((video) => {
                  const isActive = activeVideo && activeVideo.id === video.id;
                  const isChecked = checkedIds.includes(video.id);
                  const { state, coverage, activeGaps, cachedMB } = video.stats;

                  return (
                    <article
                      key={video.id}
                      className={`cf-tile ${isActive ? 'active' : ''} ${isChecked ? 'checked' : ''}`}
                      onClick={() => handleSelectVideo(video)}
                      onContextMenu={e=>context(e,video)}
                      onDoubleClick={()=>handleSelectVideo(video,true)}
                    >
                      <div className="cf-thumb-wrap">
                        <img
                          src={photos[video.id] || undefined}
                          alt={video.title}
                          className="cf-thumb-img"
                          loading="lazy"
                        />
                        <div className="cf-thumb-scrim" />

                        <button
                          type="button"
                          className={`cf-check-btn ${isChecked ? 'checked' : ''}`}
                          onDoubleClick={e=>e.stopPropagation()}
                          onClick={(e) => toggleCheck(video.id, e)}
                          aria-label={`选择 ${video.title}`}
                        >
                          <Check size={12} strokeWidth={2.8} />
                        </button>

                        <span className={`cf-thumb-status cf-status-${state}`}>
                          {state === 'exported' && (
                            <>
                              <CheckCircle2 size={10} /> 已导出
                            </>
                          )}
                          {state === 'complete' && <>完整</>}
                          {state === 'incomplete' && (
                            <>
                              <AlertTriangle size={10} /> 缺 {activeGaps.length} 段
                            </>
                          )}
                          {state === 'watching' && (
                            <>
                              <Radio size={10} /> 补片中
                            </>
                          )}
                        </span>

                        <span className="cf-thumb-res mono">{video.resShort}</span>
                        <span className="cf-thumb-duration mono">
                          {formatTime(video.duration)}
                        </span>

                        {/* Edge-to-edge coverage micro-bar */}
                        <div className="cf-micro-timeline" aria-hidden="true">
                          {video.segments.map((seg) => {
                            const widthPct = ((seg.end - seg.start) / video.duration) * 100;
                            const isCached = seg.type === 'cached' || seg.status === 'patched';
                            const cls = isCached
                              ? state === 'exported' || state === 'complete'
                                ? 'cached-full'
                                : 'cached'
                              : seg.status === 'watching'
                              ? 'watching'
                              : 'gap';
                            return (
                              <div
                                key={seg.id}
                                className={`cf-micro-seg ${cls}`}
                                style={{ width: `${widthPct}%` }}
                              />
                            );
                          })}
                        </div>
                      </div>

                      <div className="cf-tile-meta">
                        <div className="cf-tile-title-row">
                          <span className="cf-tile-title" title={video.title}>
                            {video.title}
                          </span>
                          <span
                            className={`cf-tile-pct mono ${
                              state === 'watching'
                                ? 'live'
                                : activeGaps.length === 0
                                ? 'ok'
                                : 'gap'
                            }`}
                          >
                            {Math.round(coverage)}%
                          </span>
                        </div>
                        <div className="cf-tile-sub mono">
                          <span>
                            {formatMB(cachedMB)}
                            {activeGaps.length > 0 && <span className="cf-total"> / {formatMB(video.totalMB)}</span>}
                          </span>
                          <span>{video.updatedAt}</span>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <div className="cf-list">
                {visibleVideos.map((video) => {
                  const isActive = activeVideo && activeVideo.id === video.id;
                  const isChecked = checkedIds.includes(video.id);
                  const { state, coverage, activeGaps, cachedMB } = video.stats;

                  return (
                    <div
                      key={video.id}
                      className={`cf-list-row ${isActive ? 'active' : ''}`}
                      onClick={() => handleSelectVideo(video)}
                      onContextMenu={e=>context(e,video)}
                      onDoubleClick={()=>handleSelectVideo(video,true)}
                    >
                      <button
                        type="button"
                        className={`cf-list-check ${isChecked ? 'checked' : ''}`}
                        onDoubleClick={e=>e.stopPropagation()}
                          onClick={(e) => toggleCheck(video.id, e)}
                        aria-label={`选择 ${video.title}`}
                      >
                        <Check size={11} strokeWidth={2.8} />
                      </button>

                      <div className="cf-list-thumb">
                        <img src={photos[video.id] || undefined} alt={video.title} />
                      </div>

                      <div style={{ minWidth: 0 }}>
                        <div className="cf-tile-title">{video.title}</div>
                        <div className="cf-gap-sub cf-row-meta">
                          {video.resShort} · {formatTime(video.duration)} · {formatMB(cachedMB)}
                        </div>
                      </div>

                      <div className="cf-list-bar-wrap">
                        <div className="cf-list-mini-bar">
                          {video.segments.map((seg) => {
                            const w = ((seg.end - seg.start) / video.duration) * 100;
                            const isCached = seg.type === 'cached' || seg.status === 'patched';
                            return (
                              <div
                                key={seg.id}
                                className={`cf-micro-seg ${
                                  isCached
                                    ? activeGaps.length === 0
                                      ? 'cached-full'
                                      : 'cached'
                                    : seg.status === 'watching'
                                    ? 'watching'
                                    : 'gap'
                                }`}
                                style={{ width: `${w}%` }}
                              />
                            );
                          })}
                        </div>
                        <span className="cf-gap-sub mono">
                          {Math.round(coverage)}%
                          {activeGaps.length > 0 ? ` · 缺 ${activeGaps.length} 段` : ' · 完整'}
                        </span>
                      </div>

                      <span className={`cf-row-status ${state}`}>
                        {state === 'exported'
                          ? '已导出'
                          : state === 'watching'
                          ? '补片中'
                          : state === 'complete'
                          ? '可导出'
                          : '待补片'}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        {/* ---------- Right Pane: Preview Stage + Gap Timeline + Inspector ---------- */}
        {activeVideo && visibleVideos.length>0 && (
          <section className="cf-inspector" aria-label="视频预览与缺口检查">
            {/* 1. Preview Stage */}
            <div className="cf-stage-section">
              <div className="cf-stage-header">
                <div className="cf-stage-title-wrap">
                  <h2 className="cf-stage-title">{activeVideo.title}</h2>

                </div>
                <span className={`cf-thumb-status cf-status-${activeVideo.stats.state}`} style={{ position: 'static' }}>
                  {activeVideo.stats.state === 'exported' && '已导出'}
                  {activeVideo.stats.state === 'complete' && '完整可导出'}
                  {activeVideo.stats.state === 'incomplete' &&
                    `缺 ${activeVideo.stats.activeGaps.length} 处缓存`}
                  {activeVideo.stats.state === 'watching' && '正在监听补片'}
                </span>
              </div>

              <div className="cf-stage-viewport">
                {videoURL ? (
                  <video ref={player} src={videoURL} className="cf-stage-frame" playsInline
                    onTimeUpdate={e=>setCurrentTime(Math.min(activeVideo.duration, seek+e.currentTarget.currentTime))}
                    onEnded={continueClip} />
                ) : (
                  <img src={photos[activeVideo.id] || undefined} alt={activeVideo.title}
                    className={`cf-stage-frame ${isPlayheadInGap ? 'in-gap' : ''}`} />
                )}
                {loadingClip && <div className="cf-loading">正在解码预览…</div>}
                <div className="cf-stage-hud-top">
                  <span className="cf-hud-chip mono">
                    {activeVideo.resolution} · {activeVideo.fps}fps
                  </span>
                  {activeVideo.stats.isWatching ? (
                    <span className="cf-hud-chip live">
                      <Radio size={11} /> {demo?'样片补齐演示':'每 3 秒检查新增分片'}
                    </span>
                  ) : (
                    <span className="cf-hud-chip mono">{activeVideo.codec}</span>
                  )}
                </div>

                {isPlayheadInGap ? (
                  <div className="cf-gap-overlay">
                    <div className="cf-gap-overlay-badge mono">
                      <AlertTriangle size={13} />
                      <span>
                        缓存缺失区间 · {formatTime(currentSegment.start)} –{' '}
                        {formatTime(currentSegment.end)} ({formatMB(currentSegment.sizeMB)})
                      </span>
                    </div>
                    <div className="cf-gap-overlay-sub">
                      {currentSegment.status === 'watching'
                        ? '正在监听补片，请在 Telegram 播放此区间'
                        : activeVideo.exported ? '本地已有完整文件，可以直接播放此段。' : '在 Telegram 播放此区间或跳至下一段。'}
                    </div>
                    <div className="cf-gap-overlay-actions">
                      <button
                        type="button"
                        className="cf-btn cf-btn-live"
                        onClick={() => { if (activeVideo.exported) {setShowFile(true);jump(currentTime,true);} else startWatchGap(activeVideo); }}
                        disabled={currentSegment.status === 'watching'}
                      >
                        <Radio size={13} />
                        <span>
                          {activeVideo.exported ? '从完整文件播放' : currentSegment.status === 'watching' ? '补片监听中...' : '补齐并导出'}
                        </span>
                      </button>
                      <button
                        type="button"
                        className="cf-btn"
                        onClick={jumpAfterCurrentGap}
                      >
                        <SkipForward size={13} />
                        <span>跳至下一可用段</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  <div
                    className="cf-stage-play-overlay"
                    onClick={() => playPause()}
                  >
                    <div className="cf-stage-play-circle">
                      {playing ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: 2 }} />}
                    </div>
                  </div>
                )}
              </div>

              {/* Transport Controls */}
              <div className="cf-transport">
                <div className="cf-transport-left">
                  <button
                    type="button"
                    className="cf-btn cf-btn-icon"
                    onClick={() => {
                      if (isPlayheadInGap) {
                        jumpAfterCurrentGap();
                      } else {
                        playPause();
                      }
                    }}
                    title={playing ? '暂停' : '播放预览'}
                  >
                    {playing ? <Pause size={13} /> : <Play size={13} />}
                  </button>

                  <button
                    type="button"
                    className="cf-btn cf-btn-icon cf-btn-ghost"
                    onClick={() => jump(Math.max(0,currentTime-10),playing)}
                    title="后退 10 秒"
                  >
                    <SkipBack size={13} />
                  </button>

                  <button
                    type="button"
                    className="cf-btn cf-btn-icon cf-btn-ghost"
                    onClick={() =>
                      jump(Math.min(activeVideo.duration-.01,currentTime+10),playing)
                    }
                    title="前进 10 秒"
                  >
                    <SkipForward size={13} />
                  </button>

                  <span className="cf-timecode mono">
                    {formatTime(currentTime)}{' '}
                    <span>/ {formatTime(activeVideo.duration)}</span>
                  </span>
                </div>

                <div className="cf-transport-right">
                  {activeVideo.stats.activeGaps.length > 0 && (
                    <button
                      type="button"
                      className="cf-btn cf-btn-sm cf-btn-gap"
                      onClick={jumpToNextGap}
                      title="定位到下一处缓存缺口"
                    >
                      <AlertTriangle size={11} />
                      <span>定位缺口</span>
                    </button>
                  )}

                  <button
                    type="button"
                    className="cf-btn cf-btn-sm cf-btn-ghost mono"
                    onClick={() =>
                      setPlaybackRate((r) => (r === 1 ? 1.5 : r === 1.5 ? 2 : 1))
                    }
                    title="切换倍速"
                  >
                    {playbackRate}x
                  </button>

                  <button
                    type="button"
                    className="cf-btn cf-btn-icon cf-btn-ghost"
                    onClick={() => setMuted((m) => !m)}
                    title={muted ? '取消静音' : '静音'}
                  >
                    {muted ? <VolumeX size={13} /> : <Volume2 size={13} />}
                  </button>
                </div>
              </div>
            </div>

            {/* 2. Interactive Chunk & Gap Timeline */}
            <div className="cf-timeline-section">
              <div className="cf-timeline-meta">
                <div className="cf-timeline-stats mono">
                  <span>
                    {activeVideo.hasCache ? "缓存覆盖 " : "本地文件 "}
                    <strong className="cf-stat-strong">
                      {activeVideo.stats.coverage.toFixed(1)}%
                    </strong>
                  </span>
                  <span>
                    {formatMB(activeVideo.stats.cachedMB)} / {formatMB(activeVideo.totalMB)}
                  </span>
                  <span>
                    {activeVideo.indexed ? "估算时间" : "时间未知"}
                  </span>
                </div>
                <div className="cf-timeline-legend">
                  <span className="cf-legend-item">
                    <span className="cf-legend-swatch cached" /> 已缓存
                  </span>
                  <span className="cf-legend-item">
                    <span className="cf-legend-swatch gap" /> 缺片区间
                  </span>
                </div>
              </div>

              <div
                className="cf-timeline-track-wrap"
                ref={timelineRef}
                onClick={handleTimelineClick}
                title="点击时间轴跳转预览或选中缺口"
              >
                <div className="cf-timeline-track">
                  {activeVideo.segments.map((seg) => {
                    const widthPct = ((seg.end - seg.start) / activeVideo.duration) * 100;
                    const isGap = seg.type === 'gap';
                    const gapNum =
                      isGap
                        ? activeVideo.stats.allGaps.findIndex((g) => g.id === seg.id) + 1
                        : 0;

                    let segCls = 'cached';
                    if (seg.status === 'patched') segCls = 'patched';
                    else if (isGap && seg.status === 'watching') segCls = 'watching';
                    else if (isGap && seg.status === 'ignored') segCls = 'gap ignored';
                    else if (isGap) segCls = 'gap';
                    else if (activeVideo.stats.activeGaps.length === 0) segCls = 'cached full-ok';

                    return (
                      <div
                        key={seg.id}
                        className={`cf-tl-seg ${segCls} ${
                          focusedGapId === seg.id ? 'focused' : ''
                        }`}
                        style={{ width: `${widthPct}%` }}
                        onClick={(e) => {
                          if (isGap && seg.status !== 'patched') {
                            e.stopPropagation();
                            seekToGap(seg);
                            setDetailTab('gaps');
                          }
                        }}
                      >
                        {seg.status === 'watching' && (
                          <div
                            className="cf-tl-seg-fill"
                            style={{ transform: `scaleX(${(seg.fillPct || 0) / 100})` }}
                          />
                        )}
                        {isGap && seg.status !== 'patched' && widthPct > 6.5 && (
                          <span className="cf-tl-gap-tag mono">
                            {seg.status === 'watching' ? `监听` : `#${gapNum}`}
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div
                  className="cf-playhead"
                  style={{
                    left: `${Math.min(100, (currentTime / activeVideo.duration) * 100)}%`,
                  }}
                />
              </div>

              <div className="cf-timeline-ticks mono">
                <span>00:00</span>
                <span>{formatTime(activeVideo.duration * 0.25)}</span>
                <span>{formatTime(activeVideo.duration * 0.5)}</span>
                <span>{formatTime(activeVideo.duration * 0.75)}</span>
                <span>{formatTime(activeVideo.duration)}</span>
              </div>
            </div>

            {/* 3. Actionable Gaps / Playable Clips / Media Details */}
            <div className="cf-detail-panel">
              <div className="cf-detail-tabs">
                <div className="cf-tab-list" role="tablist">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={detailTab === 'gaps'}
                    className={`cf-tab-btn ${detailTab === 'gaps' ? 'active' : ''}`}
                    onClick={() => setDetailTab('gaps')}
                  >
                    <span>缺口处理</span>
                    <span
                      className={`cf-tab-badge mono ${
                        activeVideo.stats.activeGaps.length > 0 ? 'gap' : ''
                      }`}
                    >
                      {activeVideo.stats.activeGaps.length}
                    </span>
                  </button>

                  <button
                    type="button"
                    role="tab"
                    aria-selected={detailTab === 'clips'}
                    className={`cf-tab-btn ${detailTab === 'clips' ? 'active' : ''}`}
                    onClick={() => setDetailTab('clips')}
                  >
                    <span>可播片段</span>
                    <span className="cf-tab-badge mono">
                      {activeVideo.stats.playableClips.length}
                    </span>
                  </button>

                  <button
                    type="button"
                    role="tab"
                    aria-selected={detailTab === 'meta'}
                    className={`cf-tab-btn ${detailTab === 'meta' ? 'active' : ''}`}
                    onClick={() => setDetailTab('meta')}
                  >
                    <span>媒体信息</span>
                  </button>
                </div>
              </div>

              <div className="cf-detail-body">
                {detailTab === 'gaps' && (
                  <div className="cf-gap-list">
                    {activeVideo.stats.allGaps.length === 0 ? (
                      <div className="cf-complete-note">
                        <div className="cf-complete-left">
                          <ShieldCheck size={18} color="var(--ok)" />
                          {activeVideo.exported ? '已保存到本地，双击可预览。' :
                            activeVideo.complete ? '缓存连续，导出时将校验分片并逐帧解码。' :
                              '尚未取得完整索引，请从头播放并重新扫描。'}
                        </div>
                      </div>
                    ) : (
                      activeVideo.stats.allGaps.map((gap, idx) => {
                        const dur = gap.end - gap.start;
                        const statusCls = gap.status || 'missing';
                        return (
                          <div
                            key={gap.id}
                            className={`cf-gap-row ${statusCls} ${
                              focusedGapId === gap.id ? 'focused' : ''
                            }`}
                          >
                            <div className="cf-gap-info">
                              <div className="cf-gap-head mono">
                                <span className={`cf-gap-index ${statusCls}`}>
                                  {statusCls === 'patched'
                                    ? '已补齐'
                                    : statusCls === 'watching'
                                    ? `监听中`
                                    : `缺口 #${idx + 1}`}
                                </span>
                                <span>
                                  {formatTime(gap.start)} – {formatTime(gap.end)}
                                </span>
                              </div>
                              <div className="cf-gap-sub mono">
                                缺 {Math.round(dur)} 秒 · {formatMB(gap.sizeMB)}
                                {statusCls === 'ignored' ? ' · 已忽略提醒' : ''}
                              </div>
                            </div>

                            <div className="cf-gap-actions">
                              <button
                                type="button"
                                className="cf-btn cf-btn-sm cf-btn-ghost"
                                onClick={() => seekToGap(gap)}
                                title="定位播放头到此缺口"
                              >
                                定位
                              </button>

                              {statusCls !== 'patched' && !activeVideo.exported && (
                                <>
                                  <button
                                    type="button"
                                    className="cf-btn cf-btn-sm cf-btn-live"
                                    disabled={statusCls === 'watching' || activeVideo.exported}
                                    onClick={() => startWatchGap(activeVideo, gap.id)}
                                  >
                                    <Radio size={11} />
                                    <span>{statusCls === 'watching' ? '监听中' : '补片'}</span>
                                  </button>

                                  <button
                                    type="button"
                                    className="cf-btn cf-btn-sm cf-btn-ghost"
                                    onClick={() => setVideos(prev=>prev.map(v=>v.id!==activeId?v:{...v,segments:v.segments.map(
                                      s=>s.id!==gap.id?s:{...s,status:s.status==='ignored'?'missing':'ignored'}
                                    )}))}
                                    title={statusCls === 'ignored' ? '恢复关注此缺口' : '忽略提醒'}
                                  >
                                    {statusCls === 'ignored' ? (
                                      <RotateCcw size={11} />
                                    ) : (
                                      <EyeOff size={11} />
                                    )}
                                  </button>
                                </>
                              )}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}

                {detailTab === 'clips' && (
                  <div className="cf-gap-list">
                    {activeVideo.stats.playableClips.map((clip, idx) => {
                      const checked = !!activeClipSelection[clip.id];
                      const dur = clip.end - clip.start;
                      return (
                        <div
                          key={clip.id}
                          className="cf-clip-row"
                          onClick={() => toggleClipSelect(clip.id)}
                        >
                          <div className="cf-clip-left">
                            <span className={`cf-list-check ${checked ? 'checked' : ''}`}>
                              <Check size={11} strokeWidth={2.8} />
                            </span>
                            <div>
                              <div className="cf-gap-head mono">
                                <span>片段 {idx + 1}</span>
                                <span style={{ color: 'var(--text-secondary)' }}>
                                  {formatTime(clip.start)} – {formatTime(clip.end)}
                                </span>
                              </div>
                              <div className="cf-gap-sub mono">
                                时长 {formatTime(dur)} · 约 {formatMB(clip.sizeMB)} · 按关键帧裁切
                              </div>
                            </div>
                          </div>

                          <button
                            type="button"
                            className="cf-btn cf-btn-sm cf-btn-ghost"
                            onClick={(e) => {
                              e.stopPropagation();
                              jump(clip.start+.1,true);
                            }}
                          >
                            <Play size={11} />
                            <span>预览</span>
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}

                {detailTab === 'meta' && (
                  <div className="cf-meta-grid">
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">缓存标识 (Cache Key)</span>
                      <span className="cf-meta-val mono">{activeVideo.id}</span>
                    </div>
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">分辨率与帧率</span>
                      <span className="cf-meta-val mono">
                        {activeVideo.resolution} · {activeVideo.fps} fps
                      </span>
                    </div>
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">音视频编码</span>
                      <span className="cf-meta-val mono">{activeVideo.codec}</span>
                    </div>
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">缓存分片 / 写入时间</span>
                      <span className="cf-meta-val mono">
                        {activeVideo.chunks} 片 · {activeVideo.updatedAt}
                      </span>
                    </div>
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">输出状态</span>
                      <span className="cf-meta-val">
                        {activeVideo.exported
                          ? activeVideo.path
                          : '尚未导出到目标目录'}
                      </span>
                    </div>
                    <div className="cf-meta-item">
                      <span className="cf-meta-key">完整性校验</span>
                      <span className="cf-meta-val">
                        {activeVideo.stats.activeGaps.length === 0
                          ? activeVideo.complete ? '字节连续 · 导出时解码校验' : '等待完整索引'
                          : `缺失 ${activeVideo.stats.activeGaps.length} 段，支持补片或分片合并`}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Contextual Inspector Action Footer */}
              <div className="cf-inspector-footer">
                <span className="cf-inspector-footer-hint">
                  {activeVideo.exported ? '已保存完整文件' : activeVideo.stats.activeGaps.length > 0
                    ? `已选 ${chosenClips.length} 段可用片段 (${formatTime(chosenClipsDur)})`
                    : activeVideo.exported
                    ? '当前目录已存在对应导出文件'
                    : '完整缓存，支持无损重封装'}
                </span>

                <div className="cf-inspector-footer-actions">
                  {activeVideo.exported ? <>
                    <button className="cf-btn" onClick={()=>reveal(activeVideo)}>定位文件</button>
                    <button className="cf-btn cf-btn-primary" onClick={()=>call('open',{ids:[activeId],generation}).catch(e=>showToast(String(e)))}>系统播放</button>
                  </> : <>
                    {activeVideo.stats.activeGaps.length>0 && <button className="cf-btn"
                      disabled={!chosenClips.length || !activeVideo.indexed || activeVideo.stats.isWatching}
                      onClick={()=>enqueueExport([activeVideo],true)}>
                      <Scissors size={12}/>导出可用片段 ({chosenClips.length})
                    </button>}
                    <button className="cf-btn cf-btn-primary" disabled={activeVideo.stats.isWatching}
                      onClick={()=>enqueueExport([activeVideo])}>
                      <Download size={12}/>{activeVideo.complete ? '导出' : '补齐并导出'} {exportFormat}
                    </button>
                  </>}
                </div>
              </div>
            </div>
          </section>
        )}
        {!activeVideo && <section className="cf-inspector cf-empty">
          <Film size={32}/><span>{scanning?'正在读取缓存…':'在 Telegram 播放视频后，点击重扫'}</span>
        </section>}
      </main>

      {/* ==================== Bottom Batch & Export Dock ==================== */}
      <footer className="cf-dock">
        <div
          className="cf-dock-progress-line"
          style={{ transform: `scaleX(${exportedRatio / 100})` }}
          title={`已导出占比 ${Math.round(exportedRatio)}%`}
        />

        <div className="cf-dock-left">
          <div className={`cf-selection-pill ${checkedIds.length > 0 ? 'active' : ''}`}>
            <Layers size={12} />
            <span className="mono">
              已选 {checkedIds.length} 项
              {checkedIds.length > 0 && <span className="cf-selection-size"> · {formatMB(checkedTotalMB)}</span>}
            </span>
          </div>

          {checkedIds.length > 0 && (
            <>
              <button
                type="button"
                className="cf-btn cf-btn-live"
                onClick={handleBatchWatch}
              >
                <Radio size={12} />
                <span>补齐并导出</span>
              </button>

              <button
                type="button"
                className="cf-btn cf-btn-ghost" disabled={activeTaskCount>0}
                onClick={e=>context(e,null)}
              >
                <Trash2 size={12} />
                <span>删除</span>
              </button>

              <button
                type="button"
                className="cf-btn cf-btn-ghost"
                onClick={() => {
                  setCheckedIds([]);

                }}
              >
                清空
              </button>
            </>
          )}
        </div>

        <div className="cf-dock-right">
          <button className="cf-btn cf-btn-icon" title="打开保存目录" onClick={()=>reveal()}><FolderOpen size={15}/></button>
          <button
            type="button"
            className="cf-dest-pill"
            title="点击切换导出目录"
            onClick={()=>choose('destination')} disabled={demo || activeTaskCount>0 || scanning}
          >
            <FolderOpen size={12} />
            <span className="cf-dest-label">导出到</span>
            <span className="mono">{destination}</span>
          </button>

          <select
            className="cf-select mono"
            value={exportFormat}
            onChange={(e) => setExportFormat(e.target.value)}
            aria-label="导出格式"
          >
            <option value="MP4">MP4</option>
            <option value="MKV">MKV</option>
          </select>

          <button
            type="button"
            className="cf-btn cf-btn-primary"
            disabled={!exportable.length || deleting}
            onClick={() => enqueueExport(exportable)}
          >
            <Download size={13} />
            <span>导出所选 ({exportable.length})</span>
          </button>
        </div>
      </footer>

      {/* ==================== Floating Task Queue Drawer ==================== */}
      {drawerOpen && (
        <aside className="cf-task-drawer" aria-label="后台任务队列">
          <div className="cf-drawer-head">
            <div className="cf-drawer-title">
              <Activity size={14} color="currentColor" />
              <span>任务队列 ({tasks.length})</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
              <button
                type="button"
                className="cf-btn cf-btn-sm cf-btn-ghost"
                onClick={() =>
                  call('clear').then(syncTasks).catch(e=>showToast(String(e)))
                }
              >
                清除已完成
              </button>
              <button
                type="button"
                className="cf-btn cf-btn-icon cf-btn-ghost"
                onClick={() => setDrawerOpen(false)}
                aria-label="关闭任务队列"
              >
                <X size={14} />
              </button>
            </div>
          </div>

          <div className="cf-drawer-list">
            {tasks.length === 0 ? (
              <div className="cf-empty" style={{ height: 120 }}>
                <Info size={18} />
                <div>暂无运行或历史任务</div>
              </div>
            ) : (
              tasks.map((task) => (
                <div key={task.id} className="cf-task-item">
                  <div className="cf-task-top">
                    <span className="cf-task-name">{task.title}</span>
                    <span
                      className="mono"
                      style={{
                        fontSize: 11,
                        color:
                          task.status === 'done'
                            ? 'var(--ok)'
                            : task.status === 'watching'
                            ? 'var(--live)'
                            : 'var(--accent)',
                      }}
                    >
                      {({done:'完成',cancelled:'已取消',failed:'失败'})[task.status] || `${task.progress}%`}
                    </span>
                    {busy(task) && <button className="cf-btn cf-btn-sm" onClick={()=>call('stop',{id:task.id}).then(syncTasks).catch(e=>showToast(String(e)))}>取消</button>}
                  </div>

                  <div className="cf-progress-track">
                    <div
                      className={`cf-progress-fill ${task.status}`}
                      style={{ transform: `scaleX(${task.progress / 100})` }}
                    />
                  </div>

                  <div className="cf-task-meta">
                    <span>
                      {task.kind} · {task.detail}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </aside>
      )}

      {warning && <button className="cf-toast" style={{pointerEvents:'auto'}} onClick={()=>setWarning('')}>{warning} ×</button>}
      {menu && <div className="cf-shade menu-back" onMouseDown={()=>setMenu(null)} onContextMenu={e=>{ e.preventDefault();setMenu(null); }}>
        <div className="cf-menu" style={{left:menu.x,top:menu.y}} onMouseDown={e=>e.stopPropagation()}>
          {menu.video && <>
            <button onClick={()=>{handleSelectVideo(menu.video,true);setMenu(null);}}>播放预览</button>
            <button onClick={()=>{reveal(menu.video);setMenu(null);}}>{menu.video.exported?'定位文件':'打开保存目录'}</button>
            <button onClick={()=>{enqueueExport(menu.items);setMenu(null);}}>导出所选 ({menu.items.length})</button>
          </>}
          {!demo && <button disabled={activeTaskCount>0} onClick={()=>{
            setMenu(null);
            handleRescan('hide',undefined,{ids:menu.items.map(v=>v.id),generation});
          }}>仅从列表隐藏 ({menu.items.length})</button>}
          {menu.items.some(v=>v.hasCache) && <button disabled={activeTaskCount>0} onClick={()=>askDelete(menu.items,'cache')}>{demo?'移除展示样片':'删除本地缓存'} ({menu.items.filter(v=>v.hasCache).length})…</button>}
          {menu.items.some(v=>v.exported) && <button disabled={activeTaskCount>0} onClick={()=>askDelete(menu.items,'trash')}>删除导出文件 ({menu.items.filter(v=>v.exported).length})…</button>}
        </div>
      </div>}
      {about && <div className="cf-shade">
        <section className="cf-confirm" role="dialog" aria-modal="true" aria-label="关于 CacheFlow">
          <h3>CacheFlow · v{version}</h3>
          <p>点击检查更新时会访问 GitHub Releases。视频和缓存始终在本机处理。</p>
          <p role="status">{updating ? '正在查询 GitHub…' : update?.message}</p>
          <div className="cf-gap-actions">
            <button className="cf-btn" onClick={()=>call('notices').catch(e=>setUpdate({message:String(e)}))}>开源许可</button>
            <button className="cf-btn" onClick={()=>setAbout(false)}>关闭</button>
            {update?.tag
              ? <button className="cf-btn cf-btn-primary" onClick={()=>call('open_release',{tag:update.tag}).catch(e=>setUpdate({message:String(e)}))}>查看新版</button>
              : <button className="cf-btn cf-btn-primary" disabled={updating} onClick={checkUpdate}>检查更新</button>}
          </div>
        </section>
      </div>}
      {privacy && <div className="cf-shade">
        <section className="cf-confirm" role="alertdialog">
          <h3>{privacy==='personal'?'切换到个人库？':'恢复隐藏记录？'}</h3>
          <p>{privacy==='personal'?'将加载本机私人视频和目录。隐藏的记录会继续隐藏。':'所有已隐藏的视频将重新出现在个人库中。'}</p>
          <div className="cf-gap-actions">
            <button autoFocus className="cf-btn" onClick={()=>setPrivacy(null)}>取消</button>
            <button className="cf-btn cf-btn-primary" onClick={()=>{
              setPrivacy(null);
              if(privacy==='personal') changeMode();
              else handleRescan('restore');
            }}>确认</button>
          </div>
        </section>
      </div>}
      {prompt && <div className="cf-shade">
        <section className="cf-confirm" role="alertdialog">
          <h3>{prompt.action==='cache'?(demo?'本次展示中移除样片？':'永久删除 Telegram 缓存？'):'将导出文件移至回收站？'}</h3>
          <p>共 {prompt.targets.length} 项，约 {formatMB(prompt.targets.reduce((n,v)=>n+(prompt.action==='cache'?v.cachedMB:v.fileMB),0))}</p>
          <ul>{prompt.targets.map(v=><li key={v.id}>{prompt.action==='cache'?v.title+' · '+v.id:v.path}</li>)}</ul>
          <div className="cf-gap-actions">
            <button autoFocus disabled={deleting} className="cf-btn" onClick={()=>setPrompt(null)}>取消</button>
            <button className="cf-btn cf-btn-danger" disabled={deleting} onClick={remove}>
              {deleting?'处理中…':prompt.action==='cache'?(demo?'移除样片':'永久删除缓存'):'移至回收站'}
            </button>
          </div>
        </section>
      </div>}
      {/* ==================== Toast Notification ==================== */}
      {toast && (
        <div className="cf-toast" role="status">
          <CheckCircle2 size={13} color="currentColor" />
          <span>{toast.msg}</span>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
