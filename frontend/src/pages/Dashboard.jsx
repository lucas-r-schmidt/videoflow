import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Sparkles, Scissors, Send, RefreshCw, Flame, Clock, Calendar,
  Upload, Link2, CheckCircle2, AlertCircle, Play, Download,
  Copy, Check, Smartphone, Sliders, Zap, Film, Trash2, ClipboardPaste,
  ShieldCheck, Shield, Plus, X, Edit2, Save
} from 'lucide-react'
import { api } from '../App'

const PLATFORMS = [
  { id: 'buffer', label: 'Buffer Gateway (TikTok, Reels, Shorts)', emoji: '🚀', desc: 'Disparo multi-rede automático' },
]

const BUFFER_CHANNELS = [
  { id: 'tiktok',    name: 'TikTok',          icon: '🎵', desc: 'Disparo no feed' },
  { id: 'instagram', name: 'Instagram Reels', icon: '📸', desc: 'Feed & Reels' },
  { id: 'youtube',   name: 'YouTube Shorts',  icon: '🔴', desc: 'Shorts oficial' },
  { id: 'facebook',  name: 'Facebook Reels',  icon: '📘', desc: 'Página & Reels' },
]

const FACEBOOK_ENABLED_PROFILES = new Set(['recortume', 'clipe-que-vale', 'lukai-cortes'])

const STATUS_META = {
  queued:      { label: 'Na Fila',      cls: 'badge-muted',   step: 1 },
  downloading: { label: 'Baixando',     cls: 'badge-info',    step: 1 },
  analyzing:   { label: 'Analisando IA',cls: 'badge-info',    step: 2 },
  processing:  { label: 'Renderizando', cls: 'badge-warn',    step: 4 },
  publishing:  { label: 'Publicando',   cls: 'badge-warn',    step: 5 },
  done:        { label: 'Concluído',    cls: 'badge-success', step: 5 },
  failed:      { label: 'Falhou',       cls: 'badge-danger',  step: 0 },
  cancelled:   { label: 'Cancelado',    cls: 'badge-muted',   step: 0 },
}

const PROGRESS = {
  queued: 8,
  downloading: 24,
  analyzing: 50,
  processing: 76,
  publishing: 92,
  done: 100,
  failed: 0,
  cancelled: 0,
}

const PIPELINE_STEPS = [
  { num: 1, label: 'Recebendo e baixando vídeo fonte' },
  { num: 2, label: 'Transcrevendo áudio com Whisper IA' },
  { num: 3, label: 'Diretor IA selecionando clímax e copy viral' },
  { num: 4, label: 'Renderizando 9:16 + Jump Cut + Legendas' },
  { num: 5, label: 'Publicando no destino / Finalizando' },
]

const HOOK_SUGGESTIONS = [
  { label: '✨ IA Contextual (Fala Real)', value: '' },
  { label: '⚡ A Reação que Calou o Estúdio', value: 'A REAÇÃO QUE CALOU O ESTÚDIO 😱' },
  { label: '❓ Você Faria o Mesmo?', value: 'VOCÊ FARIA O MESMO NO LUGAR DELE? 👀' },
  { label: '🔥 A Verdade que Ninguém Fala', value: 'A VERDADE QUE NINGUÉM CONTA 🔥' },
  { label: '🙏 O Gesto que Emocionou', value: 'O GESTO QUE EMOCIONOU A TODOS ❤️' },
  { label: '🧠 Descobriu em Segundos', value: 'ELE DESCOBRIU EM SEGUNDOS! 🧠' },
]

const CTA_SUGGESTIONS = [
  { label: '🔥 Curte & Segue', value: 'CURTE, COMPARTILHA E SEGUE PARA MAIS! 🔥' },
  { label: '👀 Parte 2 no Perfil', value: 'SEGUE PARA NÃO PERDER A PARTE 2! 👀' },
  { label: '💬 Comente sua Opinião', value: 'O QUE VOCÊ FARIA? COMENTE SUA OPINIÃO! 💬' },
  { label: '📌 Salva para Lembrar', value: 'SALVA ESSE VÍDEO PARA NÃO ESQUECER! 📌' },
  { label: '🚀 Envie para Amigos', value: 'COMPARTILHE COM QUEM PRECISA VER ISSO! 🚀' },
]

import {
  TOGURO_SLIMEX_VIDEOS, ACHISMOS_VIDEOS, NOBRE_INVESTIDOR_VIDEOS,
  BEFITWAY_VIDEOS, SICOOB_VIDEOS, PODPAH_REALOFICIAL_VIDEOS,
  AI_PREDICTIONS_DRIVE_URL, KIKO_CHICABANA_DRIVE_FOLDER_ID,
  KIKO_CHICABANA_DRIVE_VIDEOS, RAFA_JUNIOR_DRIVE_VIDEOS,
  detectSourceFromInput, getSuggestedScheduleTime, formatDurationSec,
  formatNobreInvestidorCaption, formatBeFitWayCaption, formatRafaJuniorCaption,
  formatSicoobCaption, formatPodpahRealOficialCaption, formatAiPredictionsCaption,
  formatJonVlogsCaption, formatRobozinhoCaption, formatKikoChicabanaCaption,
  formatPerfeitosMentirososCaption, buildFullComplianceCaption, getPartCaption,
} from '../data/campaigns'

export default function Dashboard() {
  // ── Input & Source State ──────────────────────────────────────
  const [inputMode, setInputMode]           = useState('link') // 'link' | 'upload'
  const [url, setUrl]                       = useState('')
  const [sectionStart, setSectionStart]     = useState('')
  const [sectionEnd, setSectionEnd]         = useState('')
  const [uploadFile, setUploadFile]         = useState(null)
  const [isDragging, setIsDragging]         = useState(false)
  const [uploadPct, setUploadPct]           = useState(0)
  const [nobreVideos, setNobreVideos]       = useState(NOBRE_INVESTIDOR_VIDEOS)
  const [loadingNobreVideos, setLoadingNobreVideos] = useState(false)
  const [befitwayVideos, setBeFitWayVideos] = useState(BEFITWAY_VIDEOS)
  const [loadingBeFitWayVideos, setLoadingBeFitWayVideos] = useState(false)
  const [podpahVideos, setPodpahVideos] = useState(PODPAH_REALOFICIAL_VIDEOS)
  const [loadingPodpahVideos, setLoadingPodpahVideos] = useState(false)
  const [rafaJuniorVideos, setRafaJuniorVideos] = useState(RAFA_JUNIOR_DRIVE_VIDEOS)
  const [loadingRafaJuniorVideos, setLoadingRafaJuniorVideos] = useState(false)
  const [kikoVideos, setKikoVideos] = useState(KIKO_CHICABANA_DRIVE_VIDEOS)
  const [loadingKikoVideos, setLoadingKikoVideos] = useState(false)
  const fileInputRef                        = useRef(null)

  const handleRefreshKikoVideos = async () => {
    setLoadingKikoVideos(true)
    try {
      const { data } = await api.get('/channels/gdrive-folder-videos', {
        params: { folder_id: KIKO_CHICABANA_DRIVE_FOLDER_ID, include_subfolders: true },
      })
      if (Array.isArray(data) && data.length > 0) {
        setKikoVideos(data)
        addToast(`${data.length} vídeos sincronizados do Google Drive oficial do Kiko Chicabana!`, 'success')
      } else {
        addToast('Nenhum vídeo novo retornado; mantendo lista padrão.', 'info')
      }
    } catch {
      addToast('Não foi possível sincronizar o Drive agora; usando lista local.', 'warning')
    } finally {
      setLoadingKikoVideos(false)
    }
  }

  const handleRefreshRafaJuniorVideos = async () => {
    setLoadingRafaJuniorVideos(true)
    try {
      const { data } = await api.get('/channels/gdrive-folder-videos', {
        params: { folder_id: '1OFuV24zVf3901CRb9-3AcC3UTse5bo2F', include_subfolders: true },
      })
      if (Array.isArray(data) && data.length > 0) {
        const sorted = [...data.filter(v => v.has_audio), ...data.filter(v => !v.has_audio)]
        setRafaJuniorVideos(sorted)
        addToast(`${sorted.length} vídeos sincronizados do Google Drive oficial!`, 'success')
      } else {
        addToast('Nenhum vídeo novo retornado; mantendo lista padrão (63 vídeos).', 'info')
      }
    } catch {
      addToast('Não foi possível sincronizar o Drive agora; usando lista local.', 'warning')
    } finally {
      setLoadingRafaJuniorVideos(false)
    }
  }

  const handleRefreshNobreVideos = async () => {
    setLoadingNobreVideos(true)
    try {
      const { data } = await api.get('/channels/latest-videos', {
        params: { handle: '@nobreinvestidor', limit_videos: 22, limit_streams: 12 },
      })
      if (Array.isArray(data) && data.length > 0) {
        setNobreVideos(data)
        addToast(`${data.length} vídeos e lives atualizados do canal @nobreinvestidor!`, 'success')
      } else {
        addToast('Nenhum vídeo novo retornado; mantendo acervo padrão.', 'info')
      }
    } catch {
      addToast('Não foi possível atualizar agora; usando lista local.', 'warning')
    } finally {
      setLoadingNobreVideos(false)
    }
  }

  const handleRefreshBeFitWayVideos = async () => {
    setLoadingBeFitWayVideos(true)
    try {
      const { data } = await api.get('/channels/latest-videos', {
        params: { handle: '@BeFitWay', limit_videos: 10, limit_streams: 0, limit_shorts: 45 },
      })
      if (Array.isArray(data) && data.length > 0) {
        setBeFitWayVideos(data)
        addToast(`${data.length} vídeos atualizados do canal @BeFitWay!`, 'success')
      } else {
        addToast('Nenhum vídeo novo retornado; mantendo lista padrão.', 'info')
      }
    } catch {
      addToast('Não foi possível atualizar agora; usando lista local.', 'warning')
    } finally {
      setLoadingBeFitWayVideos(false)
    }
  }

  const handleRefreshPodpahVideos = async () => {
    setLoadingPodpahVideos(true)
    try {
      const { data } = await api.get('/channels/latest-videos', {
        params: { handle: '@podpah', limit_videos: 20, limit_streams: 15, limit_shorts: 0 },
      })
      if (Array.isArray(data) && data.length > 0) {
        setPodpahVideos(data)
        addToast(`${data.length} vídeos atualizados do canal @podpah!`, 'success')
      } else {
        addToast('Nenhum vídeo novo retornado; mantendo lista padrão.', 'info')
      }
    } catch {
      addToast('Não foi possível atualizar agora; usando lista local.', 'warning')
    } finally {
      setLoadingPodpahVideos(false)
    }
  }

  // ── Preset & Cut Config State ─────────────────────────────────
  const [activePreset, setActivePreset]     = useState('viral_ai') // 'viral_ai' | 'series_parts' | 'custom'
  const [nichePreset, setNichePreset]       = useState('general') // 'general' | 'emotional' | 'debate'
  const [footballCutType, setFootballCutType] = useState('rapido') // 'rapido' | 'seguir_jogada' | 'monetizacao' | 'edit_estadio' | 'custom'
  const [tab, setTab]                       = useState('highlights') // 'highlights' | 'sequential'
  const [aspectMode, setAspectMode]         = useState('fill') // 'fill' | 'blur' | 'split'
  const [subtitleStyle, setSubStyle]        = useState('karaoke') // 'karaoke' | 'simple' | 'none'
  const [enableHook, setEnableHook]         = useState(true)
  const [hookText, setHookText]             = useState('')
  const [maxClipDuration, setMaxClipDuration] = useState(45)
  const [splitLongClips, setSplitLongClips] = useState(false)
  const [autoClips, setAutoClips]           = useState(true)
  const [maxClips, setMaxClips]             = useState(3)
  const [jumpCut, setJumpCut]               = useState(true)
  const [parts, setParts]                   = useState(70)
  const [maxSeqParts, setMaxSeqParts]       = useState(0) // 0 = todas as partes
  const [isCustomDuration, setIsCustomDuration] = useState(false)
  const [isCustomSeqParts, setIsCustomSeqParts] = useState(false)
  const [showAdvanced, setShowAdvanced]     = useState(false)

  // ── Tratamentos Audiovisuais e Acabamento Editorial ──
  const [enableBgm, setEnableBgm]           = useState(true)
  const [speedBoost, setSpeedBoost]         = useState(1.0)
  const [enableHeadline, setEnableHeadline] = useState(true)
  const [enableTeaser, setEnableTeaser]     = useState(false)
  const [horizontalFlip, setHorizontalFlip] = useState(false)
  const [watermarkText, setWatermarkText]   = useState('')
  const [enableCover, setEnableCover]       = useState(true)
  const [enableCta, setEnableCta]           = useState(true)
  const [ctaMode, setCtaMode]               = useState('ai') // 'ai' | 'custom'
  const [customCtaText, setCustomCtaText]   = useState('')
  const [includePartNumbers, setIncludePartNumbers] = useState(true)
  const [showFairUse, setShowFairUse]       = useState(false)

  // ── Compliance, Takedowns & Kill Switch (Sprint 3) ────────────
  const [takedowns, setTakedowns]           = useState([])
  const [showTakedownsModal, setShowTakedownsModal] = useState(false)
  const [takedownsLoading, setTakedownsLoading]     = useState(false)
  const [confirmKillJob, setConfirmKillJob] = useState(null)

  // ── Cut.Pro API (Leitura Gratuita: saldo, extrato, conexões, templates, pré-análise) ─
  const [cutproOverview, setCutproOverview] = useState(null)
  const [loadingCutpro, setLoadingCutpro]   = useState(false)
  const [showCutproModal, setShowCutproModal] = useState(false)
  const [cutproInfoUrl, setCutproInfoUrl]   = useState('')
  const [cutproInfoResult, setCutproInfoResult] = useState(null)
  const [loadingCutproInfo, setLoadingCutproInfo] = useState(false)

  // ── Destination & Schedule State ──────────────────────────────
  const [destinationMode, setDestMode]      = useState('publish') // 'publish' | 'download_only'
  const [platforms, setPlatforms]           = useState(['tiktok', 'instagram', 'youtube', 'facebook'])
  const [publishMode, setPublishMode]       = useState('shareNow') // 'shareNow' | 'addToQueue' | 'scheduled'
  const [dueAt, setDueAt]                   = useState(getSuggestedScheduleTime)
  const [bufferProfiles, setBufferProfiles] = useState([
    { id: 'clipe-que-vale', name: 'Clipe que Vale', description: 'Canal principal' },
    { id: 'lukai-cortes', name: 'LukAI Cortes', description: 'Conteúdo • Ideias • Entretenimento' },
    { id: 'recortume', name: 'Recortume', description: 'Canal de cortes e curadoria' },
    { id: 'bible-reels', name: 'Bíblia Reels', description: 'Versículos e reflexões' },
    { id: 'atlas-do-futuro', name: 'Atlas do Futuro', description: 'Curiosidades e futuro' },
  ])
  const [bufferProfile, setBufferProfile]   = useState('clipe-que-vale')

  // ── Authorized Channels & Moderation State ──────────────────
  const [showChannelsModal, setShowChannelsModal] = useState(false)
  const [authorizedChannels, setAuthorizedChannels] = useState([])
  const [channelsLoading, setChannelsLoading] = useState(false)
  const [newChanName, setNewChanName]       = useState('')
  const [newChanUrl, setNewChanUrl]         = useState('')
  const [newChanDelay, setNewChanDelay]     = useState(24)
  const [newChanCategory, setNewChanCategory] = useState('podcast_oficial')
  const [newChanLicense, setNewChanLicense]   = useState('standard_with_rules')
  const [newChanProof, setNewChanProof]       = useState('')
  const [newChanPreset, setNewChanPreset]     = useState('podcast_mesa')
  const [newChanNotes, setNewChanNotes]     = useState('')
  const [addingChannel, setAddingChannel]   = useState(false)
  const [checkingChannels, setCheckingChannels] = useState(false)
  const [actionLoadingId, setActionLoadingId] = useState(null)
  const [requiresApproval, setRequiresApproval] = useState(true)

  // ── Descoberta Creative Commons (Pilar 3) ───────────────────
  const [ccSearchQuery, setCcSearchQuery]   = useState('')
  const [ccSearchResults, setCcSearchResults] = useState([])
  const [ccSearching, setCcSearching]       = useState(false)

  // ── Jobs, Gallery & UI Feedback State ─────────────────────────
  const [jobs, setJobs]                     = useState([])
  const [jobsLoading, setJobsLoading]       = useState(true)
  const [jobsError, setJobsError]           = useState('')
  const [jobSearch, setJobSearch]           = useState('')

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key !== 'Escape') return
      if (showChannelsModal) setShowChannelsModal(false)
      if (showCutproModal) setShowCutproModal(false)
      if (showTakedownsModal) setShowTakedownsModal(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [showChannelsModal, showCutproModal, showTakedownsModal])
  const [jobFilter, setJobFilter]           = useState('all') // 'all' | 'done' | 'active' | 'failed'
  const [selectedClipIdx, setSelectedClipIdx] = useState({}) // { [jobId]: index }
  const [selectedPublishClips, setSelectedPublishClips] = useState({}) // { [jobId]: number[] }
  const [copiedId, setCopiedId]             = useState(null)
  const [loading, setLoading]               = useState(false)
  const [toasts, setToasts]                 = useState([])
  const [confirmCancelId, setConfirmCancelId] = useState(null)
  const [reprocessingJobId, setReprocessingJobId] = useState(null)
  const [editingCaptionJobId, setEditingCaptionJobId] = useState(null)
  const [editCaptionDraft, setEditCaptionDraft] = useState('')
  const [isSavingCaption, setIsSavingCaption] = useState(false)

  const addToast = useCallback((msg, type = 'info') => {
    const id = Date.now() + Math.random()
    setToasts(prev => [...prev, { id, msg, type }])
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, 4200)
  }, [])

  // ── Fetch Authorized Channels ─────────────────────────────────
  const fetchChannels = useCallback(async () => {
    setChannelsLoading(true)
    try {
      const { data } = await api.get('/channels/')
      if (Array.isArray(data)) setAuthorizedChannels(data)
    } catch {
      // Silencioso se rota ainda não estiver montada
    } finally {
      setChannelsLoading(false)
    }
  }, [])

  // ── Fetch Buffer Gateway Profiles ────────────────────────────
  const fetchBufferProfiles = useCallback(async () => {
    try {
      const { data } = await api.get('/jobs/buffer-profiles')
      if (Array.isArray(data) && data.length) {
        setBufferProfiles(data)
      }
    } catch {
      // Silencioso; mantém perfis de fallback
    }
  }, [])

  useEffect(() => {
    fetchChannels()
    fetchBufferProfiles()
  }, [fetchChannels, fetchBufferProfiles])

  const handleAddChannel = async (e) => {
    e.preventDefault()
    if (!newChanName.trim() && !newChanUrl.trim()) {
      addToast('Informe o nome ou link do canal.', 'warn')
      return
    }
    setAddingChannel(true)
    try {
      await api.post('/channels/', {
        name: newChanName.trim() || 'Novo Canal',
        channel_url: newChanUrl.trim() || null,
        min_delay_hours: Number(newChanDelay) || 0,
        policy_notes: newChanNotes.trim() || null,
        category: newChanCategory,
        license_type: newChanLicense,
        proof_url: newChanProof.trim() || null,
        default_niche_preset: newChanPreset,
      })
      addToast('Canal adicionado à Whitelist!', 'success')
      setNewChanName('')
      setNewChanUrl('')
      setNewChanNotes('')
      setNewChanProof('')
      fetchChannels()
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao cadastrar canal.', 'error')
    } finally {
      setAddingChannel(false)
    }
  }

  const handleSearchCreativeCommons = async (e) => {
    e?.preventDefault()
    if (!ccSearchQuery.trim()) {
      addToast('Digite um tema para buscar vídeos Creative Commons.', 'warn')
      return
    }
    setCcSearching(true)
    try {
      const { data } = await api.get('/channels/discover-cc', { params: { q: ccSearchQuery.trim(), limit: 6 } })
      if (Array.isArray(data)) {
        setCcSearchResults(data)
        if (data.length === 0) {
          addToast('Nenhum vídeo Creative Commons encontrado para este termo.', 'info')
        }
      }
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao buscar vídeos CC.', 'error')
    } finally {
      setCcSearching(false)
    }
  }

  const handleSelectCCVideo = (v) => {
    setUrl(v.url)
    applyPreset('educativo_cc')
    setShowChannelsModal(false)
    addToast(`Vídeo selecionado: ${v.title} (Licença CC aberta)`, 'success')
  }

  const handleToggleChannel = async (channel) => {
    try {
      await api.patch(`/channels/${channel.id}`, { is_active: !channel.is_active })
      fetchChannels()
      addToast(`Canal ${!channel.is_active ? 'ativado' : 'desativado'}.`, 'info')
    } catch {
      addToast('Erro ao atualizar status do canal.', 'error')
    }
  }

  const handleDeleteChannel = async (channelId) => {
    try {
      await api.delete(`/channels/${channelId}`)
      fetchChannels()
      addToast('Canal removido da Whitelist.', 'info')
    } catch {
      addToast('Erro ao remover canal.', 'error')
    }
  }

  const handleToggleAutoWatch = async (channel) => {
    try {
      await api.patch(`/channels/${channel.id}`, { auto_watch: !channel.auto_watch })
      fetchChannels()
      addToast(`Monitoramento automático ${!channel.auto_watch ? 'ativado' : 'pausado'}.`, 'info')
    } catch {
      addToast('Erro ao atualizar monitoramento do canal.', 'error')
    }
  }

  const handleCheckChannelsNow = async () => {
    setCheckingChannels(true)
    try {
      const { data } = await api.post('/channels/check-all')
      addToast(data.message || 'Varredura concluída!', 'info')
      fetchJobs(false)
      fetchChannels()
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao verificar canais.', 'error')
    } finally {
      setCheckingChannels(false)
    }
  }

  const getSelectedClipsForJob = (job) => {
    const total = (job.output_files || []).length
    if (Object.prototype.hasOwnProperty.call(selectedPublishClips, job.job_id)) {
      return selectedPublishClips[job.job_id]
    }
    return Array.from({ length: total }, (_, i) => i)
  }

  const togglePublishClip = (job, idx) => {
    const current = getSelectedClipsForJob(job)
    const next = current.includes(idx)
      ? current.filter(i => i !== idx)
      : [...current, idx].sort((a, b) => a - b)
    setSelectedPublishClips(prev => ({ ...prev, [job.job_id]: next }))
  }

  const handlePublishJob = async (jobId, publishMode = null, selectedClips = null) => {
    if (Array.isArray(selectedClips) && selectedClips.length === 0) {
      addToast('Selecione ao menos um corte para publicar.', 'error')
      return
    }
    setActionLoadingId(jobId)
    try {
      const payload = {}
      if (publishMode) payload.publish_mode = publishMode
      if (Array.isArray(selectedClips)) payload.selected_clips = selectedClips
      const { data } = await api.post(`/jobs/${jobId}/publish`, payload)
      addToast(
        data.publish_mode === 'addToQueue'
          ? '📥 Publicação aprovada e colocada na fila do Buffer!'
          : '⚡ Publicação aprovada e disparo iniciado!',
        'success'
      )
      setJobs(prev => prev.map(j => j.job_id === jobId ? data : j))
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao publicar job.', 'error')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleUpdatePublishMode = async (jobId, mode) => {
    setActionLoadingId(jobId)
    try {
      const { data } = await api.patch(`/jobs/${jobId}/publish-mode`, { publish_mode: mode })
      setJobs(prev => prev.map(j => j.job_id === jobId ? data : j))
      addToast(
        mode === 'addToQueue'
          ? '📥 Modo alterado: Fila do Buffer'
          : '⚡ Modo alterado: Disparo Imediato',
        'info'
      )
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao alterar modo de disparo.', 'error')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleUpdateBufferProfile = async (jobId, profile) => {
    setActionLoadingId(jobId)
    try {
      const { data } = await api.patch(`/jobs/${jobId}/publish-mode`, { buffer_profile: profile })
      setJobs(prev => prev.map(j => j.job_id === jobId ? data : j))
      const found = bufferProfiles.find(p => p.id === profile)
      addToast(`Perfil alterado para: ${found ? found.name : profile}`, 'info')
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao alterar perfil Buffer.', 'error')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleRejectJob = async (jobId) => {
    try {
      const { data } = await api.post(`/jobs/${jobId}/reject`)
      addToast('Job marcado como rejeitado.', 'info')
      setJobs(prev => prev.map(j => j.job_id === jobId ? data : j))
    } catch {
      addToast('Erro ao rejeitar job.', 'error')
    }
  }

  // ── Fetch Takedowns & Kill Switch ──────────────────────────────
  const fetchTakedowns = useCallback(async () => {
    setTakedownsLoading(true)
    try {
      const { data } = await api.get('/compliance/takedowns')
      if (Array.isArray(data)) setTakedowns(data)
    } catch {
      // Silencioso se rota ainda não montada
    } finally {
      setTakedownsLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchTakedowns()
  }, [fetchTakedowns])

  const fetchCutproOverview = useCallback(async () => {
    setLoadingCutpro(true)
    try {
      const { data } = await api.get('/cutpro/overview')
      setCutproOverview(data)
    } catch {
      // Silencioso caso Cut.Pro não esteja configurado ou offline
    } finally {
      setLoadingCutpro(false)
    }
  }, [])

  useEffect(() => {
    fetchCutproOverview()
  }, [fetchCutproOverview])

  const handleAnalyzeCutproVideo = async (e) => {
    e?.preventDefault?.()
    const target = (cutproInfoUrl || url || '').trim()
    if (!target) {
      addToast('Cole uma URL para pré-analisar no Cut.Pro.', 'warn')
      return
    }
    setLoadingCutproInfo(true)
    setCutproInfoResult(null)
    try {
      const { data } = await api.post('/cutpro/videos/info', { url: target })
      setCutproInfoResult(data)
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Falha ao consultar pré-análise no Cut.Pro.', 'error')
    } finally {
      setLoadingCutproInfo(false)
    }
  }

  const handleKillJob = async (jobId, reason = 'Kill Switch acionado pelo usuário') => {
    setActionLoadingId(jobId)
    try {
      const { data } = await api.post(`/jobs/${jobId}/kill`, null, { params: { reason } })
      addToast('🛑 Kill Switch acionado! Solicitação de exclusão disparada.', 'warn')
      setJobs(prev => prev.map(j => j.job_id === jobId ? data : j))
      setConfirmKillJob(null)
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Erro ao executar Kill Switch.', 'error')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleResolveTakedown = async (takedownId) => {
    try {
      await api.post(`/compliance/takedowns/${takedownId}/resolve`)
      addToast('Takedown resolvido e Kill Switch executado!', 'success')
      fetchTakedowns()
      fetchJobs()
    } catch {
      addToast('Erro ao resolver takedown.', 'error')
    }
  }

  const handleRejectTakedown = async (takedownId) => {
    try {
      await api.post(`/compliance/takedowns/${takedownId}/reject`)
      addToast('Solicitação de takedown rejeitada.', 'info')
      fetchTakedowns()
    } catch {
      addToast('Erro ao rejeitar takedown.', 'error')
    }
  }

  // ── Edição de Legendas dos Jobs ───────────────────────────────
  const handleStartEditCaption = (job, currentText) => {
    setEditingCaptionJobId(job.job_id)
    setEditCaptionDraft(currentText || job.generated_caption || '')
  }

  const handleCancelEditCaption = () => {
    setEditingCaptionJobId(null)
    setEditCaptionDraft('')
  }

  const handleSaveCaption = async (job, activeIdx = 0, totalParts = 1) => {
    const jobId = job.job_id || job.id
    setIsSavingCaption(true)
    try {
      let payloadCaption = editCaptionDraft
      if (totalParts > 1 && job.generated_caption) {
        const parts = job.generated_caption.split(/\n*={10,}\n*/)
        if (parts.length >= totalParts) {
          parts[activeIdx] = editCaptionDraft
          payloadCaption = parts.join('\n\n========================================\n\n')
        }
      }

      const { data } = await api.patch(`/jobs/${jobId}/caption`, {
        caption: payloadCaption,
      })
      setJobs(prev => prev.map(j => (j.job_id === jobId || j.id === jobId) ? { ...j, ...data } : j))
      setEditingCaptionJobId(null)
      setEditCaptionDraft('')
      addToast('Legenda salva com conformidade!', 'success')
    } catch (err) {
      console.error('Erro ao salvar legenda:', err)
      addToast('Erro ao salvar legenda: ' + (err?.response?.data?.detail || err.message), 'error')
    } finally {
      setIsSavingCaption(false)
    }
  }

  const selectBufferProfile = (profileId) => {
    setBufferProfile(profileId)
    setPlatforms(prev => {
      const hasFb = prev.includes('facebook')
      if (FACEBOOK_ENABLED_PROFILES.has(profileId)) {
        return hasFb ? prev : [...prev, 'facebook']
      }
      return hasFb ? prev.filter(p => p !== 'facebook') : prev
    })
  }

  const applyFootballCutType = (typeId) => {
    setFootballCutType(typeId)
    setTab('highlights')
    setJumpCut(false)
    setHorizontalFlip(false)
    setSpeedBoost(1.0)
    setSplitLongClips(false)
    setEnableTeaser(false)
    setEnableHook(true)
    setEnableHeadline(true)
    if (typeId === 'rapido') {
      setAspectMode('sport_fit')
      setMaxClipDuration(45)
      setIsCustomDuration(false)
      setSubStyle('karaoke')
    } else if (typeId === 'seguir_jogada') {
      setAspectMode('sport_follow')
      setMaxClipDuration(45)
      setIsCustomDuration(false)
      setSubStyle('karaoke')
    } else if (typeId === 'monetizacao') {
      setAspectMode('sport_fit')
      setMaxClipDuration(65)
      setIsCustomDuration(true)
      setSubStyle('karaoke')
    } else if (typeId === 'edit_estadio') {
      setAspectMode('sport_fit')
      setMaxClipDuration(35)
      setIsCustomDuration(false)
      setSubStyle('none')
    }
  }

  // ── Apply Smart Presets ───────────────────────────────────────
  const applyPreset = (presetId) => {
    setActivePreset(presetId)
    if (presetId !== 'custom') {
      setIncludePartNumbers(true)
    }
    if (presetId === 'perfeitos_mentirosos') {
      setTab('highlights')
      setNichePreset('perfeitos_mentirosos')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableBgm(false)
      setEnableHook(true)
      setEnableHeadline(false)
      setEnableTeaser(false)
      setEnableCta(false)
      setWatermarkText('')
      setMaxClipDuration(90)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setInputMode('upload')
      setShowAdvanced(false)
    } else if (presetId === 'kiko_chicabana') {
      setTab('highlights')
      setNichePreset('kiko_chicabana')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableBgm(false)
      setEnableHook(true)
      setEnableHeadline(true)
      setEnableTeaser(false)
      setEnableCta(false)
      setWatermarkText('')
      setMaxClipDuration(90)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setInputMode('link')
      setShowAdvanced(false)
    } else if (presetId === 'robozinho19') {
      setTab('highlights')
      setNichePreset('robozinho19')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(90)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['tiktok', 'youtube'])
      setInputMode('link')
      setShowAdvanced(false)
    } else if (presetId === 'jon_vlogs') {
      setTab('highlights')
      setNichePreset('jon_vlogs')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      // Não sobrescreve bufferProfile para permitir escolher livremente o perfil no seletor
      setShowAdvanced(false)
    } else if (presetId === 'ai_predictions_2027') {
      setTab('highlights')
      setNichePreset('ai_predictions_2027')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setInputMode('link')
      if (!url.trim()) {
        setUrl(AI_PREDICTIONS_DRIVE_URL)
      }
      setShowAdvanced(false)
    } else if (presetId === 'podpah_realoficial') {
      setTab('highlights')
      setNichePreset('podpah_realoficial')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('recortume')
      setShowAdvanced(false)
    } else if (presetId === 'nobre_investidor') {
      setTab('highlights')
      setNichePreset('nobre_investidor')
      setAspectMode('blur')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['instagram', 'youtube'])
      // Não sobrescreve bufferProfile para permitir escolher livremente o novo canal no seletor
      setShowAdvanced(false)
    } else if (presetId === 'befitway') {
      setTab('highlights')
      setNichePreset('befitway')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setEnableHeadline(true)
      setEnableTeaser(false)
      setMaxClipDuration(45)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['instagram', 'tiktok', 'youtube'])
      setShowAdvanced(false)
    } else if (presetId === 'rafa_junior') {
      setTab('highlights')
      setNichePreset('rafa_junior')
      setFootballCutType('monetizacao')
      setAspectMode('sport_fit')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableBgm(true)
      setEnableHook(true)
      setEnableHeadline(true)
      setEnableTeaser(false)
      setIncludePartNumbers(false)
      setMaxClipDuration(60)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['instagram', 'tiktok', 'youtube'])
      setShowAdvanced(false)
    } else if (presetId === 'futebol_lances') {
      setTab('highlights')
      setNichePreset('futebol_lances')
      setFootballCutType('rapido')
      setAspectMode('sport_fit')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableBgm(false)
      setEnableHook(true)
      setEnableHeadline(true)
      setEnableTeaser(false)
      setIncludePartNumbers(false)
      setMaxClipDuration(45)
      setSplitLongClips(false)
      setAutoClips(true)
      setPlatforms(['instagram', 'tiktok', 'youtube'])
      setShowAdvanced(false)
    } else if (presetId === 'lukai_cortes') {
      setTab('highlights')
      setNichePreset('lukai_cortes')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(false)
      setEnableHeadline(false)
      setEnableCta(false)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('lukai-cortes')
      setShowAdvanced(false)
    } else if (presetId === 'sicoob') {
      setTab('highlights')
      setNichePreset('sicoob')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setEnableHeadline(false)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('atlas-do-futuro')
      setShowAdvanced(false)
    } else if (presetId === 'achismos_tv') {
      setTab('highlights')
      setNichePreset('achismos_tv')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'toguro_slimex') {
      setTab('highlights')
      setNichePreset('toguro_slimex')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(58)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'podcast_mesa') {
      setTab('highlights')
      setNichePreset('podcast_mesa')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(72)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'clipador') {
      setTab('highlights')
      setNichePreset('clipador')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setJumpCut(true)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(65)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'educativo_cc') {
      setTab('highlights')
      setNichePreset('educativo_cc')
      setAspectMode('blur')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(75)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'series') {
      setTab('highlights')
      setNichePreset('series')
      setAspectMode('blur')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(70)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'biblico') {
      setTab('highlights')
      setNichePreset('biblico')
      setAspectMode('blur')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setMaxClipDuration(70)
      setSplitLongClips(true)
      setAutoClips(true)
      setPlatforms(['tiktok', 'instagram'])
      setBufferProfile('bible-reels')
      setShowAdvanced(false)
    } else if (presetId === 'viral_ai') {
      setTab('highlights')
      setAspectMode('fill')
      setSubStyle('karaoke')
      setEnableHook(true)
      setMaxClipDuration(70)
      setSplitLongClips(true)
      setAutoClips(true)
      setJumpCut(true)
      setPlatforms(['tiktok', 'instagram', 'youtube'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'series_parts') {
      setTab('sequential')
      setNichePreset('series')
      setAspectMode('blur')
      setSubStyle('karaoke')
      setJumpCut(false)
      setHorizontalFlip(false)
      setSpeedBoost(1.0)
      setEnableHook(true)
      setParts(70)
      setMaxSeqParts(0)
      setPlatforms(['tiktok', 'instagram'])
      setBufferProfile('clipe-que-vale')
      setShowAdvanced(false)
    } else if (presetId === 'custom') {
      setShowAdvanced(true)
      return
    }

    if (presetId !== 'robozinho19' && presetId !== 'nobre_investidor') {
      const nextProfile =
        presetId === 'podpah_realoficial' ? 'recortume'
        : presetId === 'lukai_cortes' ? 'lukai-cortes'
        : presetId === 'biblico' ? 'bible-reels'
        : (presetId === 'jon_vlogs' || presetId === 'rafa_junior' || presetId === 'futebol_lances') ? bufferProfile
        : 'clipe-que-vale'
      setPlatforms(prev => (
        FACEBOOK_ENABLED_PROFILES.has(nextProfile)
          ? (prev.includes('facebook') ? prev : [...prev, 'facebook'])
          : prev.filter(p => p !== 'facebook')
      ))
    }
  }

  // ── Load Initial Jobs History ─────────────────────────────────
  const fetchJobs = useCallback(async (silent = false) => {
    if (!silent) {
      setJobsLoading(true)
      setJobsError('')
    }
    try {
      const { data } = await api.get('/jobs/?limit=20')
      if (Array.isArray(data)) {
        setJobs(data)
        setJobsError('')
      }
    } catch (err) {
      if (!silent) {
        setJobsError(err.response?.data?.detail || 'Não foi possível carregar o histórico de cortes.')
      }
    } finally {
      if (!silent) setJobsLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchJobs(false)
  }, [fetchJobs])

  // ── Poll Active Jobs ──────────────────────────────────────────
  const pollJobs = useCallback(async () => {
    const active = jobs.filter(j => !['done', 'failed', 'cancelled'].includes(j.status))
    if (!active.length) return
    try {
      const updated = await Promise.all(
        active.map(j => api.get(`/jobs/${j.job_id}`).then(r => r.data).catch(() => j))
      )
      setJobs(prev => prev.map(j => {
        const next = updated.find(u => u.job_id === j.job_id)
        if (next && j.status !== 'done' && next.status === 'done') {
          addToast('🎉 Corte concluído e pronto na galeria!', 'success')
        } else if (next && j.status !== 'failed' && next.status === 'failed') {
          addToast(`Falha no job: ${next.error_message || 'Erro no processamento'}`, 'error')
        }
        return next || j
      }))
    } catch {
      // ignore
    }
  }, [jobs, addToast])

  useEffect(() => {
    const id = setInterval(pollJobs, 3000)
    return () => clearInterval(id)
  }, [pollJobs])

  // ── Helpers ───────────────────────────────────────────────────
  const togglePlatform = (id) => {
    setPlatforms(prev => {
      const exists = prev.includes(id)
      if (exists) {
        if (prev.length <= 1) {
          addToast('Ao menos uma rede social deve estar selecionada.', 'warn')
          return prev
        }
        return prev.filter(p => p !== id)
      }
      return [...prev, id]
    })
  }

  const handlePasteClipboard = async () => {
    try {
      const text = await navigator.clipboard.readText()
      if (text) {
        setUrl(text.trim())
        addToast('Link colado da área de transferência!', 'success')
      }
    } catch {
      addToast('Use Ctrl+V no campo para colar o link.', 'warn')
    }
  }

  const handleFilePicked = (file) => {
    if (!file) return
    const ext = '.' + (file.name.split('.').pop() || '').toLowerCase()
    if (!['.mp4', '.mov', '.mkv', '.webm'].includes(ext)) {
      addToast('Formato inválido. Envie arquivos MP4, MOV, MKV ou WEBM.', 'error')
      return
    }
    if (file.size > 500 * 1024 * 1024) {
      addToast('O arquivo excede o limite máximo de 500 MB.', 'error')
      return
    }
    setUploadFile(file)
    addToast(`Arquivo "${file.name}" selecionado.`, 'success')
  }

  const copyToClipboard = async (text, id) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(id)
      addToast('Copy copiada para a área de transferência!', 'success')
      setTimeout(() => setCopiedId(null), 2000)
    } catch {
      addToast('Não foi possível copiar automaticamente.', 'error')
    }
  }

  // ── Submit Job (Link or File Upload) ──────────────────────────
  const submit = async () => {
    if (inputMode === 'link' && !url.trim()) {
      addToast('Cole uma URL do YouTube, Kick ou Google Drive para continuar.', 'warn')
      return
    }
    if (inputMode === 'upload' && !uploadFile) {
      addToast('Selecione um arquivo de vídeo (.mp4 ou .mov) para enviar.', 'warn')
      return
    }
    if (destinationMode === 'publish' && publishMode === 'scheduled' && !dueAt) {
      addToast('Escolha a data e o horário para o agendamento.', 'warn')
      return
    }

    let finalSourceUrl = url.trim()
    if (inputMode === 'link' && (sectionStart.trim() || sectionEnd.trim())) {
      const timeRe = /^(?:\d{1,2}:)?\d{1,2}:\d{2}$/
      const sVal = sectionStart.trim() || '00:00'
      const eVal = sectionEnd.trim() || 'inf'
      if (!timeRe.test(sVal) || (eVal !== 'inf' && !timeRe.test(eVal))) {
        addToast('Use o formato MM:SS ou HH:MM:SS no trecho (ex: 10:00 até 25:00).', 'warn')
        return
      }
      const cleanBase = finalSourceUrl.split('#')[0].trim()
      finalSourceUrl = `${cleanBase}#section=${sVal}-${eVal}`
    }

    const effectivePlatforms = destinationMode === 'publish' ? platforms : []
    const effectivePubMode = destinationMode === 'publish' ? publishMode : 'shareNow'
    const dueAtIso = (destinationMode === 'publish' && publishMode === 'scheduled' && dueAt)
      ? new Date(dueAt).toISOString()
      : null
    const finalClipsCount = tab === 'highlights'
      ? (autoClips ? 0 : maxClips)
      : maxSeqParts

    setLoading(true)
    setUploadPct(0)

    try {
      let createdJob
      if (inputMode === 'link') {
        const detected = detectSourceFromInput(url)
        const payload = {
          source_type:       detected.type,
          source_url:        finalSourceUrl,
          drive_file_id:     detected.type === 'google_drive' ? url.trim() : null,
          cut_mode:          tab,
          part_duration:     parts,
          max_clip_duration: tab === 'highlights' ? maxClipDuration : parts,
          max_clips:         finalClipsCount,
          split_long_clips:  tab === 'highlights' ? splitLongClips : true,
          jump_cut:          jumpCut,
          platforms:         effectivePlatforms,
          subtitle_style:    subtitleStyle,
          aspect_mode:       aspectMode,
          niche_preset:      nichePreset,
          enable_hook:       enableHook,
          hook_text:         enableHook ? (hookText.trim() || null) : null,
          enable_bgm:        enableBgm,
          speed_boost:       speedBoost,
          enable_headline:   enableHeadline,
          enable_teaser:     enableTeaser,
          horizontal_flip:   horizontalFlip,
          watermark_text:    watermarkText.trim() || null,
          enable_cover:      enableCover,
          enable_cta:        enableCta,
          cta_text:          enableCta ? (ctaMode === 'custom' ? (customCtaText.trim() || null) : null) : null,
          include_part_numbers: includePartNumbers,
          publish_mode:      effectivePubMode,
          due_at:            dueAtIso,
          requires_approval: requiresApproval,
          buffer_profile:    bufferProfile,
        }
        const { data } = await api.post('/jobs/', payload)
        createdJob = data
        setUrl('')
        setSectionStart('')
        setSectionEnd('')
      } else {
        const formData = new FormData()
        formData.append('file', uploadFile)
        formData.append('cut_mode', tab)
        formData.append('part_duration', String(parts))
        formData.append('max_clip_duration', String(tab === 'highlights' ? maxClipDuration : parts))
        formData.append('max_clips', String(finalClipsCount))
        formData.append('split_long_clips', String(tab === 'highlights' ? splitLongClips : true))
        formData.append('jump_cut', String(jumpCut))
        formData.append('platforms', JSON.stringify(effectivePlatforms))
        formData.append('subtitle_style', subtitleStyle)
        formData.append('aspect_mode', aspectMode)
        formData.append('niche_preset', nichePreset)
        formData.append('enable_hook', String(enableHook))
        formData.append('enable_bgm', String(enableBgm))
        formData.append('speed_boost', String(speedBoost))
        formData.append('enable_headline', String(enableHeadline))
        formData.append('enable_teaser', String(enableTeaser))
        formData.append('horizontal_flip', String(horizontalFlip))
        if (watermarkText.trim()) {
          formData.append('watermark_text', watermarkText.trim())
        }
        formData.append('enable_cover', String(enableCover))
        formData.append('enable_cta', String(enableCta))
        if (enableCta && ctaMode === 'custom' && customCtaText.trim()) {
          formData.append('cta_text', customCtaText.trim())
        }
        formData.append('include_part_numbers', String(includePartNumbers))
        formData.append('requires_approval', String(requiresApproval))
        if (enableHook && hookText.trim()) {
          formData.append('hook_text', hookText.trim())
        }
        formData.append('publish_mode', effectivePubMode)
        formData.append('buffer_profile', bufferProfile)
        if (dueAtIso) {
          formData.append('due_at', dueAtIso)
        }

        const { data } = await api.post('/jobs/upload', formData, {
          onUploadProgress: (evt) => {
            if (evt.total) {
              setUploadPct(Math.round((evt.loaded * 100) / evt.total))
            }
          }
        })
        createdJob = data
        setUploadFile(null)
      }

      setJobs(prev => [createdJob, ...prev.filter(j => j.job_id !== createdJob.job_id)])
      addToast('🚀 Processamento iniciado! Acompanhe o progresso ao vivo.', 'success')
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Falha na comunicação com o servidor.'
      addToast(`Erro: ${msg}`, 'error')
    } finally {
      setLoading(false)
      setUploadPct(0)
    }
  }

  // ── Cancel Job ────────────────────────────────────────────────
  const cancelJob = async (id) => {
    try {
      await api.post(`/jobs/${id}/cancel`)
      setJobs(prev => prev.map(j => j.job_id === id
        ? { ...j, status: 'cancelled', error_message: 'Cancelado pelo usuário' }
        : j
      ))
      setConfirmCancelId(null)
      addToast('Processamento interrompido.', 'warn')
    } catch (err) {
      addToast('Erro ao cancelar: ' + (err.response?.data?.detail || err.message), 'error')
    }
  }

  // ── Reprocess Job ─────────────────────────────────────────────
  const reprocessJob = async (id) => {
    if (reprocessingJobId === id) return
    setReprocessingJobId(id)
    try {
      const { data } = await api.post(`/jobs/${id}/reprocess`)
      setJobs(prev => prev.map(j => j.job_id === id ? data : j))
      addToast('Job enviado para reprocessamento!', 'success')
    } catch (err) {
      addToast('Erro ao reprocessar: ' + (err.response?.data?.detail || err.message), 'error')
    } finally {
      setReprocessingJobId(null)
    }
  }

  const detectedSource = detectSourceFromInput(url)
  const activeRunningJob = jobs.find(j => !['done', 'failed', 'cancelled'].includes(j.status))

  const filteredJobs = jobs.filter(j => {
    if (jobFilter === 'done' && j.status !== 'done') return false
    if (jobFilter === 'active' && ['done', 'failed', 'cancelled'].includes(j.status)) return false
    if (jobFilter === 'failed' && !['failed', 'cancelled'].includes(j.status)) return false
    const q = jobSearch.trim().toLowerCase()
    if (q) {
      const hay = `${j.job_id || ''} ${j.source_title || ''} ${j.generated_title || ''} ${j.source_url || ''}`.toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })

  const canSubmit = !loading && (
    (inputMode === 'link' && url.trim().length > 0) ||
    (inputMode === 'upload' && !!uploadFile)
  )

  return (
    <div className="page">
      {/* ── Toast Container ─────────────────────────────────────── */}
      <div className="toast-container">
        {toasts.map(t => (
          <div key={t.id} className={`toast ${t.type}`}>
            <span>{t.msg}</span>
          </div>
        ))}
      </div>

      <div className="studio-container">
        {/* ── Studio Hero Header ────────────────────────────────── */}
        <div className="studio-hero">
          <div>
            <h1 className="section-title">Studio de Cortes Inteligentes</h1>
            <p className="section-sub">
              Transforme vídeos longos em Shorts, Reels e TikToks virais em 3 passos simples.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => {
                setShowCutproModal(true)
                if (!cutproOverview) fetchCutproOverview()
              }}
              style={{ gap: 6, borderColor: 'rgba(16,185,129,0.35)', color: '#34d399' }}
              title="Saldo, contas conectadas, extrato e pré-análise gratuita (0 créditos) via API do Cut.Pro"
            >
              <Zap size={14} /> Cut.Pro
              {cutproOverview?.configured && (
                <span className="badge badge-success" style={{ padding: '1px 6px', fontSize: '.62rem', marginLeft: 2 }}>
                  {cutproOverview?.balance?.unlimited ? 'Ilimitado' : `${cutproOverview?.balance?.credits ?? 0} cr`}
                </span>
              )}
            </button>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setShowChannelsModal(true)}
              style={{ gap: 6, borderColor: 'rgba(59,130,246,0.3)', color: '#38bdf8' }}
            >
              <ShieldCheck size={14} /> Canais Autorizados ({authorizedChannels.length})
            </button>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setShowTakedownsModal(true)}
              style={{ gap: 6, borderColor: 'rgba(239,68,68,0.3)', color: '#f87171' }}
            >
              <Shield size={14} /> Takedowns / DMCA
              {takedowns.filter(t => t.status === 'pending').length > 0 && (
                <span className="badge badge-danger" style={{ padding: '1px 5px', fontSize: '.62rem', marginLeft: 2 }}>
                  {takedowns.filter(t => t.status === 'pending').length}
                </span>
              )}
            </button>
            <span className="badge badge-info">
              <Zap size={12} /> IA Multimodal + Whisper
            </span>
            <span className="badge badge-muted">
              <Smartphone size={12} /> Render 9:16 Nativo
            </span>
          </div>
        </div>

        {/* ── 2-Column Studio Grid ──────────────────────────────── */}
        <div className="studio-grid">

          {/* ════════════════════════════════════════════════════════
              COLUNA ESQUERDA: WORKFLOW EM 3 PASSOS
             ════════════════════════════════════════════════════════ */}
          <div>

            {/* ── PASSO 1: FONTE DO VÍDEO ───────────────────────── */}
            <section className="step-block">
              <div className="step-header">
                <div className="step-title-wrap">
                  <span className="step-number">1</span>
                  <div>
                    <h2 className="step-title">Fonte do Vídeo</h2>
                    <p className="step-sub">Cole um link do YouTube / Google Drive ou envie um arquivo MP4/MOV</p>
                  </div>
                </div>

                {/* Switcher Link vs Upload */}
                <div className="tabs" style={{ width: 250 }}>
                  <button
                    type="button"
                    className={`tab ${inputMode === 'link' ? 'active' : ''}`}
                    onClick={() => setInputMode('link')}
                  >
                    <Link2 size={14} /> Link
                  </button>
                  <button
                    type="button"
                    className={`tab ${inputMode === 'upload' ? 'active' : ''}`}
                    onClick={() => setInputMode('upload')}
                  >
                    <Upload size={14} /> Upload
                  </button>
                </div>
              </div>

              {inputMode === 'link' ? (
                <div className="input-group">
                  <div className="label">
                    <span>URL do YouTube, Kick (VOD/Clip) ou Google Drive</span>
                    {url.trim() && (
                      <span className="badge badge-info" style={{ fontSize: '.68rem', padding: '2px 8px' }}>
                        {detectedSource.icon} {detectedSource.label}
                      </span>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <div className="input-wrapper" style={{ flex: 1 }}>
                      <input
                        className="input"
                        placeholder="https://youtube.com/... | https://kick.com/canal/videos/... | https://drive.google.com/..."
                        value={url}
                        onChange={e => setUrl(e.target.value)}
                        onKeyDown={e => e.key === 'Enter' && canSubmit && submit()}
                        style={{ paddingRight: url ? 36 : 14 }}
                      />
                      {url && (
                        <button
                          type="button"
                          onClick={() => { setUrl(''); setSectionStart(''); setSectionEnd('') }}
                          aria-label="Limpar campo de URL"
                          title="Limpar campo"
                          style={{
                            position: 'absolute', right: 10, background: 'transparent',
                            border: 'none', color: 'var(--text-dim)', cursor: 'pointer', fontSize: '.9rem'
                          }}
                        >
                          ✕
                        </button>
                      )}
                    </div>
                    <button
                      type="button"
                      className="btn btn-outline"
                      onClick={handlePasteClipboard}
                      title="Colar da área de transferência"
                    >
                      <ClipboardPaste size={15} />
                      Colar
                    </button>
                  </div>

                  {detectedSource.isKick && (
                    <div style={{ marginTop: 8, padding: '8px 10px', background: 'rgba(83, 252, 24, 0.06)', border: '1px solid rgba(83, 252, 24, 0.25)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                        <div style={{ fontSize: '.74rem', color: '#bbf7d0' }}>
                          🟢 <strong>Recortar trecho específico da live (opcional):</strong> deixe em branco para analisar o VOD completo (720p) ou informe uma janela (baixa só o trecho em 1080p — ideal para lives de 2h+).
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <input
                            className="input"
                            style={{ width: 96, padding: '4px 8px', fontSize: '.78rem' }}
                            placeholder="Início 10:00"
                            value={sectionStart}
                            onChange={e => setSectionStart(e.target.value)}
                          />
                          <span style={{ fontSize: '.75rem', color: 'var(--text-dim)' }}>até</span>
                          <input
                            className="input"
                            style={{ width: 96, padding: '4px 8px', fontSize: '.78rem' }}
                            placeholder="Fim 25:00"
                            value={sectionEnd}
                            onChange={e => setSectionEnd(e.target.value)}
                          />
                        </div>
                      </div>
                    </div>
                  )}

                  {(activePreset === 'toguro_slimex' || nichePreset === 'toguro_slimex') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(234, 179, 8, 0.08)', border: '1px solid rgba(234, 179, 8, 0.3)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 4 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#facc15' }}>
                          🏆 Acervo Oficial da Campanha (24 Vídeos Autorizados)
                        </span>
                        <span style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                          Apenas cortes destes vídeos são elegíveis ao prêmio de R$ 10.000
                        </span>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc' }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um vídeo oficial do Toguro para preencher o link…</option>
                        {TOGURO_SLIMEX_VIDEOS.map((v, i) => (
                          <option key={i} value={v.url}>
                            {i + 1}. {v.title}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {(activePreset === 'achismos_tv' || nichePreset === 'achismos_tv') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.3)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 4 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#38bdf8' }}>
                          🎙️ Acervo Oficial da Campanha (26 Episódios Autorizados)
                        </span>
                        <span style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                          Apenas cortes destes episódios são elegíveis ao prêmio de R$ 10.000
                        </span>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc' }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um episódio oficial do AchismosTV para preencher o link…</option>
                        <optgroup label="🎙️ Achismos Podcast (24 Episódios)">
                          {ACHISMOS_VIDEOS.filter(v => v.type === 'podcast').map((v, i) => (
                            <option key={`pod-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                        <optgroup label="👥 Achismos Gerações (2 Episódios)">
                          {ACHISMOS_VIDEOS.filter(v => v.type === 'geracoes').map((v, i) => (
                            <option key={`ger-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                      </select>
                    </div>
                  )}

                  {(activePreset === 'nobre_investidor' || nichePreset === 'nobre_investidor') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.32)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#34d399' }}>
                          📈 Acervo Oficial Nobre Investidor ({nobreVideos.length} Vídeos & Lives)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={handleRefreshNobreVideos}
                            disabled={loadingNobreVideos}
                            style={{ fontSize: '.68rem', padding: '2px 8px' }}
                            title="Buscar vídeos e lives publicados recentemente no canal @nobreinvestidor"
                          >
                            {loadingNobreVideos ? 'Atualizando…' : '🔄 Atualizar do Canal'}
                          </button>
                          <a
                            href="https://www.youtube.com/@nobreinvestidor/videos"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#6ee7b7', textDecoration: 'underline' }}
                          >
                            @nobreinvestidor ↗
                          </a>
                        </div>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um vídeo ou live oficial do Nobre Investidor para preencher o link…</option>
                        <optgroup label={`🎬 Vídeos & Aulas (${nobreVideos.filter(v => v.type !== 'live').length})`}>
                          {nobreVideos.filter(v => v.type !== 'live').map((v, i) => (
                            <option key={`nobre-v-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                        <optgroup label={`🔴 Lives & Análises Gravadas (${nobreVideos.filter(v => v.type === 'live').length})`}>
                          {nobreVideos.filter(v => v.type === 'live').map((v, i) => (
                            <option key={`nobre-l-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                      </select>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>
                        ⚠️ <strong>Obrigatório:</strong> Rafael precisa aparecer visualmente no corte. Marcações automáticas: <strong>IG</strong> <code>#nobreinvestidor #mercadofinanceiro @umnobreinvestidor</code> | <strong>YT</strong> <code>#nobreinvestidor #mercadofinanceiro @nobreinvestidor</code>.
                      </div>
                    </div>
                  )}

                  {(activePreset === 'befitway' || nichePreset === 'befitway') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.32)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#34d399' }}>
                          🥗 Acervo Canal @BeFitWay ({befitwayVideos.length} Vídeos & Shorts)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={handleRefreshBeFitWayVideos}
                            disabled={loadingBeFitWayVideos}
                            style={{ fontSize: '.68rem', padding: '2px 8px' }}
                            title="Buscar vídeos e Shorts publicados no canal @BeFitWay"
                          >
                            {loadingBeFitWayVideos ? 'Atualizando…' : '🔄 Atualizar do Canal'}
                          </button>
                          <a
                            href="https://www.youtube.com/@BeFitWay/shorts"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#6ee7b7', textDecoration: 'underline' }}
                          >
                            @BeFitWay ↗
                          </a>
                        </div>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um vídeo oficial do @BeFitWay para preencher o link…</option>
                        {befitwayVideos.map((v, i) => (
                          <option key={`bfw-${i}`} value={v.url}>
                            {i + 1}. {v.title}
                          </option>
                        ))}
                      </select>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>
                        ⚠️ <strong>Dica:</strong> Se algum vídeo exclusivo da campanha estiver só no portal AutoClipper, baixe o MP4 lá e envie pela aba <strong>Enviar Arquivo</strong> com este preset ativo. <strong>Proibido Collab no IG.</strong>
                      </div>
                    </div>
                  )}

                  {(activePreset === 'rafa_junior' || nichePreset === 'rafa_junior') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(250, 204, 21, 0.08)', border: '1px solid rgba(250, 204, 21, 0.32)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#facc15' }}>
                          ⚽ Acervo Drive Rafa & Junior ({rafaJuniorVideos.length} Vídeos)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={handleRefreshRafaJuniorVideos}
                            disabled={loadingRafaJuniorVideos}
                            style={{ fontSize: '.68rem', padding: '2px 8px' }}
                            title="Sincronizar vídeos das pastas do Google Drive da campanha"
                          >
                            {loadingRafaJuniorVideos ? 'Sincronizando…' : '🔄 Atualizar Drive'}
                          </button>
                          <a
                            href="https://drive.google.com/drive/folders/1d8_0wBvHp3-p7BRVWSel2bN47k5u3G2z"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#86efac', textDecoration: 'underline' }}
                          >
                            Pasta Já c/ Áudio (53) ↗
                          </a>
                          <a
                            href="https://drive.google.com/drive/folders/1OFuV24zVf3901CRb9-3AcC3UTse5bo2F"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fde047', textDecoration: 'underline' }}
                          >
                            Drive Raiz ↗
                          </a>
                        </div>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          const chosenUrl = e.target.value
                          if (chosenUrl) {
                            setInputMode('link')
                            setUrl(chosenUrl)
                            const item = rafaJuniorVideos.find(v => v.url === chosenUrl)
                            if (item) {
                              // Vídeos da pasta 'JÁ COM ÁUDIO' já trazem a música oficial; desativa mixagem duplicada
                              setEnableBgm(!item.has_audio)
                            }
                          }
                        }}
                      >
                        <option value="">Selecione um vídeo do Google Drive da campanha (ou cole qualquer link de futebol acima)…</option>
                        <optgroup label={`🎵 Pasta JÁ COM ÁUDIO — preserva áudio original sem duplicar (${rafaJuniorVideos.filter(v => v.has_audio).length} vídeos)`}>
                          {rafaJuniorVideos.filter(v => v.has_audio).map((v, i) => (
                            <option key={`rja-${v.id || i}`} value={v.url}>
                              {v.title}
                            </option>
                          ))}
                        </optgroup>
                        <optgroup label={`🎬 Acervo Raiz — mixa "A Sua Vez Passou" automaticamente (${rafaJuniorVideos.filter(v => !v.has_audio).length} vídeos)`}>
                          {rafaJuniorVideos.filter(v => !v.has_audio).map((v, i) => (
                            <option key={`rjr-${v.id || i}`} value={v.url}>
                              {v.title}
                            </option>
                          ))}
                        </optgroup>
                      </select>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                        <span style={{ fontSize: '.7rem', color: enableBgm ? '#fde047' : '#86efac', fontWeight: 600 }}>
                          {enableBgm
                            ? '🎵 Mixagem da música "A Sua Vez Passou": ATIVA (ideal p/ vídeos externos de futebol e Acervo Raiz)'
                            : '✅ Vídeo JÁ COM ÁUDIO selecionado: mantendo áudio original da pasta (sem sobrepor a música)'}
                        </span>
                        <button
                          type="button"
                          className="btn btn-outline btn-xs"
                          style={{ fontSize: '.66rem', padding: '1px 7px' }}
                          onClick={() => setEnableBgm(prev => !prev)}
                        >
                          {enableBgm ? 'Usar áudio original' : 'Forçar mixagem da música'}
                        </button>
                      </div>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                        ⚠️ <strong>Mín. 15s</strong> · <strong>Proibido Collab</strong> · só futebol (Neymar/Santos, Super Santos 2027, Palmeiras 2026, lances gerais) · seguir perfil marcado.
                      </div>
                    </div>
                  )}

                  {(activePreset === 'rafa_junior' || nichePreset === 'rafa_junior' || activePreset === 'futebol_lances' || nichePreset === 'futebol_lances') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.28)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#34d399' }}>
                          ⚽ Tipo de Corte de Futebol {nichePreset === 'rafa_junior' ? '(Campanha Rafa & Junior)' : '(Orgânico / Livre)'}
                        </span>
                        <span style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                          jump_cut=off · speed=1.0x · sem corte no meio do lance
                        </span>
                      </div>
                      <div className="pill-row" style={{ marginBottom: 10 }}>
                        {[
                          { id: 'rapido', label: '⚡ Lances Rápidos (45s)' },
                          { id: 'seguir_jogada', label: '🎯 Seguir Jogada (4:3)' },
                          { id: 'monetizacao', label: '💰 Monetização (+60s)' },
                          { id: 'edit_estadio', label: '🎬 Edit / Estádio (s/ legenda)' },
                        ].map(t => (
                          <button
                            key={t.id}
                            type="button"
                            className={`pill ${footballCutType === t.id ? 'active' : ''}`}
                            onClick={() => applyFootballCutType(t.id)}
                          >
                            {t.label}
                          </button>
                        ))}
                      </div>

                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 10 }}>
                        <div>
                          <div style={{ fontSize: '.7rem', color: 'var(--text-dim)', marginBottom: 4 }}>Enquadramento</div>
                          <div className="pill-row">
                            <button
                              type="button"
                              className={`pill ${(aspectMode === 'sport_fit' || aspectMode === 'sport') ? 'active' : ''}`}
                              onClick={() => { setAspectMode('sport_fit'); setFootballCutType('custom') }}
                            >
                              ⚽ Campo 16:9
                            </button>
                            <button
                              type="button"
                              className={`pill ${aspectMode === 'sport_follow' ? 'active' : ''}`}
                              onClick={() => { setAspectMode('sport_follow'); setFootballCutType('custom') }}
                            >
                              🎯 Seguir 4:3
                            </button>
                          </div>
                        </div>

                        <div>
                          <div style={{ fontSize: '.7rem', color: 'var(--text-dim)', marginBottom: 4 }}>Legendas</div>
                          <div className="pill-row">
                            {[
                              { v: 'karaoke', l: '🎤 Karaokê' },
                              { v: 'simple', l: '💬 Simples' },
                              { v: 'none', l: '🚫 Sem' },
                            ].map(s => (
                              <button
                                key={s.v}
                                type="button"
                                className={`pill ${subtitleStyle === s.v ? 'active' : ''}`}
                                onClick={() => { setSubStyle(s.v); setFootballCutType('custom') }}
                              >
                                {s.l}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div>
                          <div style={{ fontSize: '.7rem', color: 'var(--text-dim)', marginBottom: 4 }}>
                            Duração variável ({maxClipDuration}s)
                          </div>
                          <div className="pill-row" style={{ alignItems: 'center' }}>
                            {[25, 35, 45, 60, 65, 90].map(sec => (
                              <button
                                key={sec}
                                type="button"
                                className={`pill ${maxClipDuration === sec ? 'active' : ''}`}
                                onClick={() => { setMaxClipDuration(sec); setIsCustomDuration(![35, 45, 60, 68, 72, 80, 85, 90, 120, 180].includes(sec)); setFootballCutType('custom') }}
                              >
                                {sec}s
                              </button>
                            ))}
                            <input
                              type="number"
                              min={15}
                              max={180}
                              value={maxClipDuration}
                              onChange={e => {
                                const val = Math.max(15, Math.min(180, Number(e.target.value) || 45))
                                setMaxClipDuration(val)
                                setIsCustomDuration(true)
                                setFootballCutType('custom')
                              }}
                              className="input"
                              style={{ width: 64, padding: '3px 6px', fontSize: '.75rem' }}
                              title="Duração personalizada em segundos (15-180s)"
                            />
                          </div>
                        </div>

                        {nichePreset === 'futebol_lances' && (
                          <div>
                            <div style={{ fontSize: '.7rem', color: 'var(--text-dim)', marginBottom: 4 }}>Música de Fundo (BGM)</div>
                            <div className="pill-row">
                              <button
                                type="button"
                                className={`pill ${!enableBgm ? 'active' : ''}`}
                                onClick={() => setEnableBgm(false)}
                              >
                                🎙️ Áudio Original
                              </button>
                              <button
                                type="button"
                                className={`pill ${enableBgm ? 'active' : ''}`}
                                onClick={() => setEnableBgm(true)}
                              >
                                🎵 BGM Sutil
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                  {(activePreset === 'sicoob' || nichePreset === 'sicoob') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(0, 174, 157, 0.09)', border: '1px solid rgba(0, 174, 157, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#00AE9D' }}>
                          💚 Acervo Oficial Sicoob (13 Vídeos Elegíveis)
                        </span>
                        <span style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                          CPM R$ 1,40 • Mín. 11s / 300 views • Motion #00AE9D automático
                        </span>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um dos 13 vídeos elegíveis do Sicoob para preencher o link…</option>
                        <optgroup label="💼 Por Trás do Negócio (6 Episódios)">
                          {SICOOB_VIDEOS.filter(v => v.type === 'negocio').map((v, i) => (
                            <option key={`sic-neg-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                        <optgroup label="💰 Mistérios do Seu Bolso (7 Episódios)">
                          {SICOOB_VIDEOS.filter(v => v.type === 'bolso').map((v, i) => (
                            <option key={`sic-bol-${i}`} value={v.url}>
                              {i + 1}. {v.title}
                            </option>
                          ))}
                        </optgroup>
                      </select>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>
                        ⚠️ <strong>Regras Sicoob:</strong> Siga <strong>@sicoob</strong>, use CTA <code>Assista o vídeo completo no canal do Sicoob</code> + <code>#sicoob #theclippers @sicoob</code>. <strong>Proibido:</strong> chamar de "banco", "cooperativa de crédito", "a Sicoob", "melhores taxas" ou usar cores roxo/azul/amarelo/vermelho/laranja.
                      </div>
                    </div>
                  )}

                  {(activePreset === 'podpah_realoficial' || nichePreset === 'podpah_realoficial') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(245, 158, 11, 0.09)', border: '1px solid rgba(245, 158, 11, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#fbbf24' }}>
                          🎙️ Campeonato Podpah 4.0 — Real Oficial ({podpahVideos.length} Vídeos)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={handleRefreshPodpahVideos}
                            disabled={loadingPodpahVideos}
                            style={{ fontSize: '.7rem', padding: '2px 8px' }}
                            title="Buscar vídeos recentes publicados no canal @podpah"
                          >
                            {loadingPodpahVideos ? 'Atualizando…' : '🔄 Atualizar @podpah'}
                          </button>
                          <a
                            href="https://realoficial.com.br/campeonatos/01kwdw2eb08wmwt1nzbny50820"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fbbf24', textDecoration: 'underline' }}
                          >
                            Painel Real Oficial ↗
                          </a>
                        </div>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          if (e.target.value) {
                            setUrl(e.target.value)
                          }
                        }}
                      >
                        <option value="">Selecione um episódio do Podpah TV ou atualize @podpah…</option>
                        {podpahVideos.map((v, i) => (
                          <option key={`podpah-${i}`} value={v.url}>
                            {i + 1}. {v.title}
                          </option>
                        ))}
                      </select>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>
                        ⚠️ <strong>Regras Podpah 4.0:</strong> Obrigatório <code>#realoficial</code> em todas as redes (TikTok, Instagram e YouTube). <strong>📅 Só vale conteúdo e corte de 2026+</strong> (atenção ao ano do episódio sugerido), vídeo com <strong>&lt; 1M views</strong> ao registrar na Real Oficial e edição própria.
                      </div>
                    </div>
                  )}

                  {(activePreset === 'ai_predictions_2027' || nichePreset === 'ai_predictions_2027') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(99, 102, 241, 0.1)', border: '1px solid rgba(99, 102, 241, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#a5b4fc' }}>
                          🤖 Campeonato AI Predictions 2027 | Augmented (Real Oficial)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={() => {
                              setInputMode('link')
                              setUrl(AI_PREDICTIONS_DRIVE_URL)
                            }}
                            style={{ fontSize: '.7rem', padding: '2px 8px' }}
                            title="Preencher link oficial da live no Google Drive"
                          >
                            📥 Usar Live do Drive
                          </button>
                          <a
                            href="https://chat.whatsapp.com/CPPvGxKm0fPDmKuu3YCoy5"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#86efac', textDecoration: 'underline' }}
                          >
                            WhatsApp Obrigatório ↗
                          </a>
                          <a
                            href="https://realoficial.com.br/campeonatos/01m9aen4m17pd079cm56p44vpj"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#a5b4fc', textDecoration: 'underline' }}
                          >
                            Painel Real Oficial ↗
                          </a>
                        </div>
                      </div>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                        ⚠️ <strong>Regras AI Predictions 2027:</strong> Só vale a <strong>live oficial no Drive</strong> (Bernardo Precht &amp; Felipe Lourenço). Legenda <strong>100% em português</strong> (chinês/outro idioma = rejeitado). Sem <code>#</code>/<code>@</code> obrigatória, <strong>proibido Collab próprio</strong>, curtidas/comentários públicos, registre no mesmo dia (<strong>R$ 6/1k views</strong>, mín. 1k views, teto R$ 800/vídeo, sem Kwai).
                      </div>
                    </div>
                  )}

                  {(activePreset === 'jon_vlogs' || nichePreset === 'jon_vlogs') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(83, 252, 24, 0.08)', border: '1px solid rgba(83, 252, 24, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#86efac' }}>
                          🎬 Campeonato Jon Vlogs 3 — Cut.Pro (R$ 50 mil • 4x R$ 400 semanais)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                          <a
                            href="https://kick.com/jonvlogs"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#86efac', textDecoration: 'underline' }}
                          >
                            Kick @jonvlogs ↗
                          </a>
                          <a
                            href="https://www.youtube.com/@JonVlogs"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fca5a5', textDecoration: 'underline' }}
                          >
                            YouTube @JonVlogs ↗
                          </a>
                          <a
                            href="https://drive.google.com/drive/folders/13h_R-8f74ofuzv5KbxPeZUNgkedRGUpZ?usp=sharing"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fde047', textDecoration: 'underline' }}
                          >
                            Overlays KICK.com/jonvlogs ↗
                          </a>
                          <a
                            href="https://cut.pro/studio/championships/136189486371078144"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#93c5fd', textDecoration: 'underline' }}
                          >
                            Painel Cut.Pro ↗
                          </a>
                        </div>
                      </div>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                        ⚠️ <strong>Regras Jon Vlogs 3 (Cut.Pro):</strong> Obrigatório <code>#publi</code> no início + <code>#cutpro #jonvlogs</code> na legenda e texto legível <code>kick.com/jonvlogs</code> na tela (aplicados automaticamente). Valem lives/VODs na Kick, vídeos recentes do YouTube e participações do Jon. <strong>Proibido:</strong> Reels em Collab, carrossel, antigos relacionamentos, cassinos/afiliados/promos, farm/bots ou reposts. Mantenha público (17/dez/2026 16:28 – 16/jan/2027 23:59).
                      </div>
                    </div>
                  )}

                  {(activePreset === 'robozinho19' || nichePreset === 'robozinho19') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(83, 252, 24, 0.08)', border: '1px solid rgba(83, 252, 24, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#86efac' }}>
                          🎮 Copa dos Cortes do Robozinho19 — Cut.Pro (R$ 40 mil • R$ 5/1k views)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                          <a
                            href="https://kick.com/robozinho19"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#86efac', textDecoration: 'underline' }}
                          >
                            Kick @robozinho19 ↗
                          </a>
                          <a
                            href="https://www.youtube.com/@M19Robozinho"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fca5a5', textDecoration: 'underline' }}
                          >
                            YouTube @M19Robozinho ↗
                          </a>
                          <a
                            href="https://www.tiktok.com/@michael19robozinho"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#f9a8d4', textDecoration: 'underline' }}
                          >
                            TikTok @michael19robozinho ↗
                          </a>
                          <a
                            href="https://drive.google.com/drive/folders/1zROwWh2vOE3WSfxzjmDPZ2l0zFPl82D_"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fde047', textDecoration: 'underline' }}
                          >
                            Drive Overlays ↗
                          </a>
                          <a
                            href="https://cut.pro/studio/championships/134697161035796480"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#93c5fd', textDecoration: 'underline' }}
                          >
                            Painel Cut.Pro ↗
                          </a>
                        </div>
                      </div>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                        ⚠️ <strong>Regras Robozinho19 (Cut.Pro):</strong> Redes exclusivas <strong>TikTok e YouTube Shorts</strong> (15s–90s sem picotar). Aplicados automaticamente: aviso <code>#publi</code> no início, texto legível <code>kick.com/robozinho19</code> fixo na tela (OCR obrigatório) e marcação por rede — TikTok: <code>#cutpro #robozinho19 @michael19robozinho</code> | YouTube: <code>#cutpro #robozinho19 @m19robozinho</code>. Foco em GTA RP/RedM, CoD, EA FC e reações. Prazo: até 31/dez/2026 às 17h (mín. 5.000 views/vídeo, teto R$ 200/vídeo).
                      </div>
                    </div>
                  )}

                  {(activePreset === 'kiko_chicabana' || nichePreset === 'kiko_chicabana') && (
                    <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(249, 115, 22, 0.08)', border: '1px solid rgba(249, 115, 22, 0.35)', borderRadius: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                        <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#fdba74' }}>
                          🎶 Kiko Chicabana Exclusive — Cut.Pro (R$ 10 mil • R$ 1/1k views)
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={handleRefreshKikoVideos}
                            disabled={loadingKikoVideos}
                            style={{ fontSize: '.68rem', padding: '2px 8px' }}
                            title="Sincronizar faixas oficiais da pasta do Google Drive da campanha"
                          >
                            {loadingKikoVideos ? 'Sincronizando…' : '🔄 Atualizar Drive'}
                          </button>
                          <a
                            href={`https://drive.google.com/drive/folders/${KIKO_CHICABANA_DRIVE_FOLDER_ID}`}
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#fde047', textDecoration: 'underline' }}
                          >
                            Pasta Drive ↗
                          </a>
                          <a
                            href="https://cut.pro/studio/championships/135085970160275456"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#93c5fd', textDecoration: 'underline' }}
                          >
                            Painel Cut.Pro ↗
                          </a>
                          <a
                            href="https://chat.whatsapp.com/B5vHS5YhrL38SaqBPNRfeb"
                            target="_blank"
                            rel="noreferrer"
                            style={{ fontSize: '.7rem', color: '#86efac', textDecoration: 'underline' }}
                          >
                            Grupo WhatsApp ↗
                          </a>
                        </div>
                      </div>
                      <select
                        className="input"
                        style={{ fontSize: '.8rem', padding: '6px 10px', background: '#0f172a', color: '#f8fafc', marginBottom: 6 }}
                        value={url}
                        onChange={e => {
                          const chosenUrl = e.target.value
                          if (chosenUrl) {
                            setInputMode('link')
                            setUrl(chosenUrl)
                          }
                        }}
                      >
                        <option value="">Selecione uma música oficial do DVD Kiko Chicabana Exclusive…</option>
                        {kikoVideos.map((v, i) => (
                          <option key={`kiko-${v.id || i}`} value={v.url}>
                            {v.title}
                          </option>
                        ))}
                      </select>
                      <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                        ⚠️ <strong>Regras Kiko Chicabana Exclusive (Cut.Pro):</strong> TikTok, Instagram Reels (<strong>Collab proibido</strong>) e YouTube Shorts (15s–90s, ideal 30s–90s, mín. 720p, áudio oficial do DVD intacto). Aplicados automaticamente: <code>#publi</code> no início da legenda/título, bloqueio de watermark/CTA externo e tags/menções obrigatórias (<code>#cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana</code>). Prazo: 15/dez/2026 até 15/jan/2027 (teto R$ 250/vídeo).
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="video/mp4,video/quicktime,video/x-matroska,video/webm,.mp4,.mov,.mkv,.webm"
                    style={{ display: 'none' }}
                    onChange={e => handleFilePicked(e.target.files?.[0])}
                  />
                  <div
                    className={`dropzone ${isDragging ? 'dragover' : ''}`}
                    role="button"
                    tabIndex={0}
                    aria-label="Selecionar ou arrastar arquivo de vídeo"
                    onClick={() => fileInputRef.current?.click()}
                    onKeyDown={e => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        fileInputRef.current?.click()
                      }
                    }}
                    onDragOver={e => { e.preventDefault(); setIsDragging(true) }}
                    onDragLeave={() => setIsDragging(false)}
                    onDrop={e => {
                      e.preventDefault()
                      setIsDragging(false)
                      handleFilePicked(e.dataTransfer.files?.[0])
                    }}
                  >
                    <div className="dropzone-icon">
                      <Upload size={22} />
                    </div>
                    {uploadFile ? (
                      <>
                        <div style={{ fontWeight: 700, fontSize: '.92rem', color: '#34d399' }}>
                          ✅ {uploadFile.name}
                        </div>
                        <div style={{ fontSize: '.76rem', color: 'var(--text-muted)' }}>
                          {(uploadFile.size / (1024 * 1024)).toFixed(1)} MB • Clique para trocar arquivo
                        </div>
                      </>
                    ) : (
                      <>
                        <div style={{ fontWeight: 700, fontSize: '.9rem' }}>
                          Arraste seu vídeo aqui ou clique para selecionar
                        </div>
                        <div style={{ fontSize: '.76rem', color: 'var(--text-dim)' }}>
                          Suporta MP4, MOV, MKV e WEBM até 500 MB
                        </div>
                      </>
                    )}
                  </div>
                  {loading && uploadPct > 0 && (
                    <div style={{ marginTop: 10 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '.75rem', marginBottom: 4 }}>
                        <span>Enviando arquivo para o Studio…</span>
                        <b>{uploadPct}%</b>
                      </div>
                      <div className="progress-track">
                        <div className="progress-bar" style={{ width: `${uploadPct}%` }} />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {(activePreset === 'perfeitos_mentirosos' || nichePreset === 'perfeitos_mentirosos') && (
                <div style={{ marginTop: 10, padding: '10px 12px', background: 'rgba(14, 165, 233, 0.08)', border: '1px solid rgba(14, 165, 233, 0.35)', borderRadius: 8 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
                    <span style={{ fontSize: '.78rem', fontWeight: 700, color: '#38bdf8' }}>
                      🎬 Perfeitos Mentirosos | Prime Video — AutoClipper (R$ 20 mil • R$ 4/1k views)
                    </span>
                    <a
                      href="https://app.autoclipper.live/campaigns/jtfh2698nlw53pfopw681rgd"
                      target="_blank"
                      rel="noreferrer"
                      style={{ fontSize: '.7rem', color: '#93c5fd', textDecoration: 'underline' }}
                    >
                      Abrir Campanha no AutoClipper ↗
                    </a>
                  </div>
                  <div style={{ fontSize: '.7rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                    ⚠️ <strong>Regras Perfeitos Mentirosos:</strong> Baixe a cena elegível dentro do AutoClipper (<em>&quot;Corte sua cena&quot;</em>) e envie aqui em <strong>Upload</strong>. Obrigatório <strong>áudio dublado PT-BR</strong>, duração <strong>15s–2m</strong>, foco em <strong>Jude e Aegan</strong>, ordem cronológica fiel e BGM desligado (sem música sem direitos). <strong>Proibido:</strong> marcar elenco, usar trailer/IA ou distorcer a história. Siga <code>@primevideobr</code> e guarde os prints de Analytics (mín. 3k views BR, ≥ 70% BR, ≥ 1% engajamento, janela 72h, teto R$ 300/clipe).
                  </div>
                </div>
              )}
            </section>

            {/* ── PASSO 2: ESTILO & INTELIGÊNCIA DE CORTE ────────── */}
            <section className="step-block">
              <div className="step-header">
                <div className="step-title-wrap">
                  <span className="step-number">2</span>
                  <div>
                    <h2 className="step-title">Estilo & Inteligência de Corte</h2>
                    <p className="step-sub">Escolha um preset de 1 clique ou personalize cada detalhe</p>
                  </div>
                </div>
                <button
                  type="button"
                  className={`btn btn-sm ${showAdvanced ? 'btn-primary' : 'btn-outline'}`}
                  onClick={() => setShowAdvanced(!showAdvanced)}
                >
                  <Sliders size={13} />
                  {showAdvanced ? 'Ocultar Ajustes Finos' : 'Ajustes Finos'}
                </button>
              </div>

              {/* Presets Rápidos de 1 Clique */}
              <div className="preset-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}>
                <button
                  type="button"
                  className={`choice-card ${activePreset === 'perfeitos_mentirosos' ? 'selected' : ''}`}
                  onClick={() => applyPreset('perfeitos_mentirosos')}
                >
                  <div className="choice-card-top">
                    <span>🎬 Perfeitos Mentirosos</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Prime Video R$ 20k</span>
                  </div>
                  <div className="choice-card-desc">
                    Série Prime Video (15s–2m, dublado PT-BR, foco Jude &amp; Aegan). #PerfeitosMentirosos #PrimeVideo #ad (@primevideobr / @PrimeVideoBR).
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'kiko_chicabana' ? 'selected' : ''}`}
                  onClick={() => applyPreset('kiko_chicabana')}
                >
                  <div className="choice-card-top">
                    <span>🎶 Kiko Chicabana</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Cut.Pro R$ 10k</span>
                  </div>
                  <div className="choice-card-desc">
                    DVD Exclusive (15s–90s, áudio oficial). #publi + #cutpro #kikochicabanaexclusive #chicabana (@kikochicabanaoficial @chicabana).
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'jon_vlogs' ? 'selected' : ''}`}
                  onClick={() => applyPreset('jon_vlogs')}
                >
                  <div className="choice-card-top">
                    <span>🎬 Jon Vlogs 3</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Cut.Pro R$ 50k</span>
                  </div>
                  <div className="choice-card-desc">
                    Cut.Pro 17/dez–16/jan (Kick &amp; YT). #publi + #cutpro #jonvlogs + kick.com/jonvlogs na tela. S/ Collab/ex/cassinos.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'rafa_junior' ? 'selected' : ''}`}
                  onClick={() => applyPreset('rafa_junior')}
                >
                  <div className="choice-card-top">
                    <span>⚽ Rafa & Junior</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>AutoClipper R$ 15k</span>
                  </div>
                  <div className="choice-card-desc">
                    Futebol (Campo Aberto 16:9 s/ zoom excessivo ou 4:3) + música "A Sua Vez Passou" (mín. 15s, s/ Collab). IG/TK @rafaejunioroficial e YT @RafaeJunior.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'futebol_lances' ? 'selected' : ''}`}
                  onClick={() => applyPreset('futebol_lances')}
                >
                  <div className="choice-card-top">
                    <span>⚽ Lances de Futebol</span>
                    <span className="badge badge-info" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Orgânico / Livre</span>
                  </div>
                  <div className="choice-card-desc">
                    Gols, dribles e defesas com Campo Aberto (16:9) ou Seguir Jogada (4:3), duração variável, legenda e BGM opcionais (sem campanha).
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'podcast_mesa' ? 'selected' : ''}`}
                  onClick={() => applyPreset('podcast_mesa')}
                >
                  <div className="choice-card-top">
                    <span>🎙️ Podcast / Mesa</span>
                    <span className="badge badge-info" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Pilar 1 (24h)</span>
                  </div>
                  <div className="choice-card-desc">
                    Flow, Podpah e mesas. Diálogo completo, sem distorção, respeitando carência de 24h.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'clipador' ? 'selected' : ''}`}
                  onClick={() => applyPreset('clipador')}
                >
                  <div className="choice-card-top">
                    <span>🚀 Clipador & Negócios</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Pilar 2</span>
                  </div>
                  <div className="choice-card-desc">
                    PrimoCast, Os Sócios e mentorias. Sacadas práticas, alta retenção e regras de ouro.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'educativo_cc' ? 'selected' : ''}`}
                  onClick={() => applyPreset('educativo_cc')}
                >
                  <div className="choice-card-top">
                    <span>🌍 Livre / Creative Commons</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Zero Risco</span>
                  </div>
                  <div className="choice-card-desc">
                    TEDx, ciência, aulas e órgãos públicos. Uso seguro sem risco de strike ou carência.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'viral_ai' ? 'selected' : ''}`}
                  onClick={() => applyPreset('viral_ai')}
                >
                  <div className="choice-card-top">
                    <span>🔥 Viral IA</span>
                    <span className="badge badge-info" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Recomendado</span>
                  </div>
                  <div className="choice-card-desc">
                    IA acha os clímax (~70s monetizáveis), Jump Cut ativo, legenda Karaokê e gancho no topo.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'series_parts' ? 'selected' : ''}`}
                  onClick={() => applyPreset('series_parts')}
                >
                  <div className="choice-card-top">
                    <span>✂️ Série em Partes</span>
                  </div>
                  <div className="choice-card-desc">
                    Divide o vídeo em partes sequenciais (Parte 1, Parte 2…) com corte na pausa de voz.
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${activePreset === 'custom' ? 'selected' : ''}`}
                  onClick={() => applyPreset('custom')}
                >
                  <div className="choice-card-top">
                    <span>🎛️ Studio Pro</span>
                  </div>
                  <div className="choice-card-desc">
                    Controle total sobre duração (30s–3m), enquadramento Blur/Fill e número de cortes.
                  </div>
                </button>
              </div>

              {/* Seletor de Nicho / Tom IA */}
              <div style={{ marginBottom: 16 }}>
                <div className="label" style={{ marginBottom: 6 }}>
                  <span>Nicho / Tom do Conteúdo</span>
                  <span style={{ fontSize: '.72rem', color: 'var(--text-dim)' }}>Direciona a IA para o clímax e a copy ideais</span>
                </div>
                <div className="choice-grid-4" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
                  {[
                    { id: 'perfeitos_mentirosos', icon: '🎬', title: 'Perfeitos Mentirosos (Prime Video)', desc: 'AutoClipper R$ 20k: Dublado PT-BR (15s–2m), foco Jude & Aegan. #PerfeitosMentirosos #PrimeVideo #ad (@primevideobr / @PrimeVideoBR)' },
                    { id: 'lukai_cortes', icon: '⚡', title: 'LukAI Cortes', desc: 'Canal Oficial: Conteúdo • Ideias • Entretenimento. Moldura PNG transparente por rede + legendas ciano' },
                    { id: 'kiko_chicabana', icon: '🎶', title: 'Kiko Chicabana (Cut.Pro)', desc: 'DVD Exclusive R$ 10k: #publi + #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana' },
                    { id: 'jon_vlogs', icon: '🎬', title: 'Jon Vlogs 3 (Cut.Pro)', desc: 'Campeonato Cut.Pro R$ 50k (17/dez–16/jan): #publi + #cutpro #jonvlogs + kick.com/jonvlogs na tela. S/ Collab/ex/cassinos' },
                    { id: 'befitway',         icon: '🥗', title: 'BeFitWay', desc: 'Campanha AutoClipper: Fitness, dieta & calorias por foto. #befitway #theclippers (@IG/TK / @YT)' },
                    { id: 'sicoob',           icon: '💚', title: 'Sicoob', desc: 'Campanha AutoClipper: Educação financeira & negócios. Motion #00AE9D, #sicoob #theclippers @sicoob' },
                    { id: 'achismos_tv',  icon: '🎙️', title: 'AchismosTV', desc: 'Campanha AutoClipper: Podcast & Gerações. Motion oficial, #achismostv #theclippers e Collab' },
                    { id: 'toguro_slimex', icon: '💪', title: 'Toguro & Slimex', desc: 'Campanha AutoClipper: Fábrica e jornada. #toguro #shapeinexplicavel #slimex (sem @)' },
                    { id: 'podcast_mesa', icon: '🎙️', title: 'Podcasts & Mesas', desc: 'Flow, Podpah: diálogos íntegros, sem distorção e carência de 24h' },
                    { id: 'clipador',     icon: '🚀', title: 'Clipador & Negócios', desc: 'Finanças, sacadas práticas, superação e regras de ouro' },
                    { id: 'educativo_cc', icon: '🌍', title: 'Livre / Creative Commons', desc: 'TEDx, ciência, aulas e palestras abertas (zero risco)' },
                    { id: 'rafa_junior',  icon: '⚽', title: 'Rafa & Junior (AutoClipper)', desc: 'Campanha Futebol: Campo Aberto 16:9 ou 4:3 + música "A Sua Vez Passou" (#rafaejunior #asuavezpassou)' },
                    { id: 'futebol_lances', icon: '⚽', title: 'Lances de Futebol', desc: 'Gols, dribles e defesas (orgânico, sem campanha) com Vision IA, Campo 16:9 ou Seguir 4:3' },
                    { id: 'debate',       icon: '⚽', title: 'Debate / Esporte', desc: 'Mesas-redondas esportivas e bastidores com contexto' },
                    { id: 'general',      icon: '⚡', title: 'Geral / Variedades', desc: 'Clímax dinâmico, revelações e curiosidades de alto impacto' },
                  ].map(n => (
                    <button
                      key={n.id}
                      type="button"
                      className={`choice-card ${nichePreset === n.id ? 'selected' : ''}`}
                      onClick={() => setNichePreset(n.id)}
                      style={{ padding: '10px 12px' }}
                    >
                      <div className="choice-card-top" style={{ fontSize: '.84rem' }}>
                        <span>{n.icon} {n.title}</span>
                      </div>
                      <div className="choice-card-desc" style={{ fontSize: '.72rem' }}>
                        {n.desc}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Controles Visuais Principais (Modo + Enquadramento) */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 14, marginBottom: 16 }}>
                {/* Modo de Corte */}
                <div>
                  <div className="label" style={{ marginBottom: 6 }}>Modo de Corte</div>
                  <div className="tabs">
                    <button
                      type="button"
                      className={`tab ${tab === 'highlights' ? 'active' : ''}`}
                      onClick={() => { setTab('highlights'); setActivePreset('custom') }}
                    >
                      <Sparkles size={13} /> Melhores Momentos
                    </button>
                    <button
                      type="button"
                      className={`tab ${tab === 'sequential' ? 'active' : ''}`}
                      onClick={() => { setTab('sequential'); setActivePreset('custom') }}
                    >
                      <Scissors size={13} /> Dividir Partes
                    </button>
                  </div>
                </div>

                {/* Enquadramento 9:16 */}
                <div>
                  <div className="label" style={{ marginBottom: 6 }}>Enquadramento 9:16</div>
                  <div className="tabs">
                    <button
                      type="button"
                      className={`tab ${aspectMode === 'fill' ? 'active' : ''}`}
                      onClick={() => setAspectMode('fill')}
                    >
                      📱 Tela Cheia
                    </button>
                    <button
                      type="button"
                      className={`tab ${aspectMode === 'screen_cam' ? 'active' : ''}`}
                      onClick={() => setAspectMode('screen_cam')}
                      title="Estilo Opus Clip: Gráfico/Apresentação no topo (1080x960) e Câmera do Rafael na base (1080x960). 100% preenchido sem barras!"
                    >
                      🖥️ Tela + Câmera
                    </button>
                    <button
                      type="button"
                      className={`tab ${aspectMode === 'split' ? 'active' : ''}`}
                      onClick={() => setAspectMode('split')}
                    >
                      👥 Split Podcast
                    </button>
                    <button
                      type="button"
                      className={`tab ${aspectMode === 'blur' ? 'active' : ''}`}
                      onClick={() => setAspectMode('blur')}
                    >
                      🌫️ Blur
                    </button>
                    <button
                      type="button"
                      className={`tab ${(aspectMode === 'sport_fit' || aspectMode === 'sport') ? 'active' : ''}`}
                      onClick={() => setAspectMode('sport_fit')}
                      title="Ideal para futebol: campo 16:9 inteiro centralizado sobre fundo desfocado (o lance nunca sai do quadro) + nitidez/cor"
                    >
                      ⚽ Campo Aberto (16:9)
                    </button>
                    <button
                      type="button"
                      className={`tab ${aspectMode === 'sport_follow' ? 'active' : ''}`}
                      onClick={() => setAspectMode('sport_follow')}
                      title="Recorte 4:3 dinâmico que acompanha a jogada com fundo desfocado + nitidez/cor"
                    >
                      ⚽ Seguir Jogada (4:3)
                    </button>
                  </div>
                </div>
              </div>

              {/* Estilo de Legenda */}
              <div style={{ marginBottom: 16 }}>
                <div className="label" style={{ marginBottom: 6 }}>
                  <span>Legendas Dinâmicas no Vídeo</span>
                  <span style={{ fontSize: '.72rem', color: 'var(--text-dim)' }}>Veja prévia no celular ao lado 👉</span>
                </div>
                <div className="choice-grid-3">
                  {[
                    { v: 'karaoke', l: '🎤 Karaokê Viral', d: 'Palavra ativa destacada em amarelo vibrante' },
                    { v: 'simple',  l: '💬 Clássica Simples', d: 'Legenda limpa com caixa escura translúcida' },
                    { v: 'none',    l: '🚫 Sem Legenda', d: 'Vídeo limpo apenas com o áudio original' },
                  ].map(({ v, l, d }) => (
                    <button
                      key={v}
                      type="button"
                      className={`choice-card ${subtitleStyle === v ? 'selected' : ''}`}
                      onClick={() => setSubStyle(v)}
                    >
                      <div className="choice-card-top">{l}</div>
                      <div className="choice-card-desc">{d}</div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Gancho Visual de Retenção (primeiros 5s) */}
              <div style={{
                padding: '14px 16px',
                background: 'rgba(245, 158, 11, 0.05)',
                border: '1px solid rgba(245, 158, 11, 0.22)',
                borderRadius: 12
              }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: enableHook ? 10 : 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Flame size={16} style={{ color: '#f59e0b' }} />
                    <div>
                      <div style={{ fontSize: '.85rem', fontWeight: 700, color: '#fbbf24' }}>
                        Gancho Viral & Teaser de Abertura (Estilo OpusClip)
                      </div>
                      <div style={{ fontSize: '.73rem', color: 'var(--text-muted)' }}>
                        Puxa 3s da frase mais chocante para o início + banner no topo para prender atenção imediata no scroll
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    className={`btn btn-xs ${enableHook ? 'btn-primary' : 'btn-outline'}`}
                    onClick={() => setEnableHook(!enableHook)}
                  >
                    {enableHook ? 'Ativado 🔥' : 'Desativado'}
                  </button>
                </div>

                {enableHook && (
                  <div>
                    <input
                      className="input"
                      style={{ fontSize: '.84rem', padding: '9px 12px', marginBottom: 8 }}
                      placeholder="Deixe em branco para a IA criar o gancho contextual perfeito ou digite aqui (ex: A REAÇÃO DO CONVIDADO 🔥)"
                      value={hookText}
                      onChange={e => setHookText(e.target.value)}
                    />
                    <div className="pill-row">
                      {HOOK_SUGGESTIONS.map(s => (
                        <button
                          key={s.label}
                          type="button"
                          className={`pill ${hookText === s.value ? 'active' : ''}`}
                          style={{ fontSize: '.71rem', padding: '4px 9px' }}
                          onClick={() => setHookText(s.value)}
                        >
                          {s.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* ── Capa Inteligente e CTA Final de Engajamento ── */}
              <div style={{
                marginTop: 14,
                padding: '12px 14px',
                background: 'rgba(56, 189, 248, 0.05)',
                borderRadius: 10,
                border: '1px solid rgba(56, 189, 248, 0.25)',
                display: 'flex',
                flexDirection: 'column',
                gap: 12
              }}>
                {/* Capa / Thumbnail */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: '1.2rem' }}>🖼️</span>
                    <div>
                      <div style={{ fontSize: '.84rem', fontWeight: 700, color: 'var(--text-main)' }}>
                        Capa Inteligente (Thumbnail de Alto Impacto)
                      </div>
                      <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                        {enableCover
                          ? 'Seta o primeiro segundo (com gancho em destaque) como miniatura no Reels e TikTok'
                          : 'Miniatura automática da plataforma'}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    className={`btn btn-xs ${enableCover ? 'btn-primary' : 'btn-outline'}`}
                    onClick={() => setEnableCover(!enableCover)}
                  >
                    {enableCover ? 'Ativada 🖼️' : 'Desativada'}
                  </button>
                </div>

                <div style={{ height: 1, background: 'var(--border)' }} />

                {/* CTA Final */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span style={{ fontSize: '1.2rem' }}>📣</span>
                      <div>
                        <div style={{ fontSize: '.84rem', fontWeight: 700, color: 'var(--text-main)' }}>
                          CTA Final de Engajamento (Últimos 3s)
                        </div>
                        <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                          {enableCta
                            ? 'Overlay sutil nos últimos segundos convidando a curtir, seguir ou comentar'
                            : 'Sem chamada para ação no final'}
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      className={`btn btn-xs ${enableCta ? 'btn-primary' : 'btn-outline'}`}
                      onClick={() => setEnableCta(!enableCta)}
                    >
                      {enableCta ? 'Ativado 📣' : 'Desativado'}
                    </button>
                  </div>

                  {enableCta && (
                    <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)' }}>
                      <div style={{ display: 'flex', gap: 6, marginBottom: 8 }}>
                        <button
                          type="button"
                          className={`btn btn-xs ${ctaMode === 'ai' ? 'btn-primary' : 'btn-outline'}`}
                          style={{ flex: 1, fontSize: '.74rem' }}
                          onClick={() => setCtaMode('ai')}
                        >
                          🤖 IA Contextual (Automático)
                        </button>
                        <button
                          type="button"
                          className={`btn btn-xs ${ctaMode === 'custom' ? 'btn-primary' : 'btn-outline'}`}
                          style={{ flex: 1, fontSize: '.74rem' }}
                          onClick={() => setCtaMode('custom')}
                        >
                          ✏️ Informar Manualmente
                        </button>
                      </div>

                      {ctaMode === 'ai' ? (
                        <div style={{ fontSize: '.72rem', color: 'var(--text-muted)', padding: '2px 4px' }}>
                          ✨ A IA criará uma chamada provocativa nos últimos 3 segundos conectada ao desfecho do vídeo (ex: curtir, seguir para a parte 2 ou comentar).
                        </div>
                      ) : (
                        <div>
                          <input
                            className="input"
                            style={{ fontSize: '.82rem', padding: '8px 10px', marginBottom: 8 }}
                            placeholder="Ex: CURTE, COMPARTILHA E SEGUE PARA MAIS! 🔥"
                            value={customCtaText}
                            onChange={e => setCustomCtaText(e.target.value)}
                          />
                          <div className="pill-row" style={{ flexWrap: 'wrap', gap: 6 }}>
                            {CTA_SUGGESTIONS.map(s => (
                              <button
                                key={s.label}
                                type="button"
                                className={`pill ${customCtaText === s.value ? 'active' : ''}`}
                                style={{ fontSize: '.69rem', padding: '3px 8px' }}
                                onClick={() => setCustomCtaText(s.value)}
                              >
                                {s.label}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div style={{ height: 1, background: 'var(--border)' }} />

                {/* Numeração de Partes na Legenda / Título */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: '1.2rem' }}>🔢</span>
                    <div>
                      <div style={{ fontSize: '.84rem', fontWeight: 700, color: 'var(--text-main)' }}>
                        Numeração de Partes na Legenda / Título
                      </div>
                      <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                        {includePartNumbers
                          ? 'Adiciona "PARTE 1 de N" na legenda e no título quando houver múltiplos cortes'
                          : 'Desativado — cortes independentes sem "Parte 1, Parte 2..." na descrição/legenda'}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    className={`btn btn-xs ${includePartNumbers ? 'btn-primary' : 'btn-outline'}`}
                    onClick={() => setIncludePartNumbers(!includePartNumbers)}
                  >
                    {includePartNumbers ? 'Ativado 🔢' : 'Desativado'}
                  </button>
                </div>
              </div>

              {/* ── Tratamentos Audiovisuais e Acabamento Editorial ── */}
              <div style={{
                marginTop: 16,
                background: 'rgba(56,189,248,0.04)',
                borderRadius: 10,
                border: '1px solid rgba(56,189,248,0.2)',
                overflow: 'hidden'
              }}>
                <button
                  type="button"
                  onClick={() => setShowFairUse(!showFairUse)}
                  style={{
                    width: '100%',
                    padding: '12px 14px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                    color: 'var(--text-main)',
                    textAlign: 'left'
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Shield size={16} color="#38bdf8" />
                    <div>
                      <div style={{ fontSize: '.84rem', fontWeight: 700, color: 'var(--text-main)' }}>
                        Acabamento Editorial & Créditos
                      </div>
                      <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                        {showFairUse
                          ? 'Clique para recolher os ajustes de áudio e acabamento'
                          : `Ativo: Trilha ${enableBgm ? 'ON' : 'OFF'} • Velocidade ${speedBoost}x • Headline ${enableHeadline ? 'ON' : 'OFF'}`}
                      </div>
                    </div>
                  </div>
                  <span className="badge badge-outline" style={{ fontSize: '.72rem', borderColor: 'rgba(56,189,248,0.35)' }}>
                    {showFairUse ? 'Recolher ▲' : 'Configurar ⚙️'}
                  </span>
                </button>

                {showFairUse && (
                  <div style={{ padding: '0 14px 14px 14px' }}>
                    <div className="choice-grid-3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 8 }}>
                      <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Trilha Neutra (BGM) 🎵</div>
                          <div style={{ fontSize: '.68rem', color: 'var(--text-muted)' }}>Música de fundo sutil</div>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-xs ${enableBgm ? 'btn-primary' : 'btn-outline'}`}
                          onClick={() => setEnableBgm(!enableBgm)}
                        >
                          {enableBgm ? 'Ativo' : 'Off'}
                        </button>
                      </div>

                      <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Aceleração de Áudio ⚡</div>
                          <div style={{ fontSize: '.68rem', color: 'var(--text-muted)' }}>Padrão natural: 1.0x</div>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-xs ${speedBoost > 1.0 ? 'btn-primary' : 'btn-outline'}`}
                          onClick={() => setSpeedBoost(speedBoost > 1.0 ? 1.0 : 1.03)}
                        >
                          {speedBoost > 1.0 ? '1.03x' : '1.0x (Natural)'}
                        </button>
                      </div>

                      <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Headline Superior 🏷️</div>
                          <div style={{ fontSize: '.68rem', color: 'var(--text-muted)' }}>Banner persistente</div>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-xs ${enableHeadline ? 'btn-primary' : 'btn-outline'}`}
                          onClick={() => setEnableHeadline(!enableHeadline)}
                        >
                          {enableHeadline ? 'Ativo' : 'Off'}
                        </button>
                      </div>

                      <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Teaser de Clímax (0s-2s) ⚡</div>
                          <div style={{ fontSize: '.68rem', color: 'var(--text-muted)' }}>Adianta frase forte (desligar em campanhas)</div>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-xs ${enableTeaser ? 'btn-primary' : 'btn-outline'}`}
                          onClick={() => setEnableTeaser(!enableTeaser)}
                        >
                          {enableTeaser ? 'Ativo' : 'Off'}
                        </button>
                      </div>

                      {showAdvanced && (
                        <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <div>
                            <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Espelhar Vídeo (Flip) 🪞</div>
                            <div style={{ fontSize: '.68rem', color: 'var(--text-muted)' }}>Inversão óptica anti-hash (Avançado)</div>
                          </div>
                          <button
                            type="button"
                            className={`btn btn-xs ${horizontalFlip ? 'btn-primary' : 'btn-outline'}`}
                            onClick={() => setHorizontalFlip(!horizontalFlip)}
                          >
                            {horizontalFlip ? 'Ativo' : 'Off'}
                          </button>
                        </div>
                      )}

                      <div style={{ padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 8, border: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 4 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <div style={{ fontSize: '.78rem', fontWeight: 700 }}>Marca d'Água do Canal ✍️</div>
                          <span style={{ fontSize: '.64rem', color: 'var(--text-dim)' }}>Opcional</span>
                        </div>
                        <input
                          className="input"
                          placeholder="Ex: @recortume"
                          value={watermarkText}
                          onChange={e => setWatermarkText(e.target.value)}
                          style={{ fontSize: '.74rem', padding: '3px 8px', height: 28 }}
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Painel de Ajustes Finos de Duração, Partes e Jump Cut */}
              {(showAdvanced || activePreset !== 'viral_ai') && (
                <div style={{
                  marginTop: 16,
                  paddingTop: 16,
                  borderTop: '1px solid var(--border)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 14
                }}>
                  {tab === 'highlights' ? (
                    <>
                      <div>
                        <div className="label" style={{ marginBottom: 8 }}>
                          <span>Duração Alvo do Clipe: <b style={{ color: 'var(--primary-lit)' }}>{formatDurationSec(maxClipDuration)}</b></span>
                          <span style={{ fontSize: '.72rem', color: maxClipDuration >= 60 ? '#34d399' : '#fbbf24', fontWeight: 600 }}>
                            {maxClipDuration >= 60 ? '💰 Garantia de Monetização (+60s no TikTok)' : '⚡ Foco em Viralização & Retenção (Shorts/Reels)'}
                          </span>
                        </div>
                        <div className="pill-row" style={{ flexWrap: 'wrap', gap: 6 }}>
                          {[
                            { s: 35,  l: '⚡ 35s (Viral Rápido)' },
                            { s: 45,  l: '🔥 45s (Alta Retenção)' },
                            { s: 60,  l: '60s (Padrão)' },
                            { s: 68,  l: '💰 68s (Monetiza TikTok)' },
                            { s: 72,  l: '💰 72s (Recomendado)' },
                            { s: 80,  l: '💰 80s (História)' },
                            { s: 85,  l: '⏱️ 85s (Alvo Reels 90s)' },
                            { s: 90,  l: '⏱️ 90s (1m 30s)' },
                            { s: 120, l: '🎬 120s (2 min)' },
                            { s: 180, l: '🎬 180s (3 min)' },
                          ].map(({ s, l }) => (
                            <button
                              key={s}
                              type="button"
                              className={`pill ${maxClipDuration === s && !isCustomDuration ? 'active' : ''}`}
                              onClick={() => {
                                setMaxClipDuration(s)
                                setIsCustomDuration(false)
                              }}
                            >
                              {l}
                            </button>
                          ))}
                          <button
                            type="button"
                            className={`pill ${isCustomDuration || ![35, 45, 60, 68, 72, 80, 85, 90, 120, 180].includes(maxClipDuration) ? 'active' : ''}`}
                            onClick={() => setIsCustomDuration(true)}
                          >
                            ✏️ Outro tempo
                          </button>
                        </div>

                        {/* Campo para configurar tempo esperado personalizado */}
                        {(isCustomDuration || ![35, 45, 60, 68, 72, 80, 85, 90, 120, 180].includes(maxClipDuration)) && (
                          <div style={{
                            marginTop: 10,
                            padding: '10px 14px',
                            background: 'rgba(56, 189, 248, 0.05)',
                            borderRadius: 8,
                            border: '1px solid rgba(56, 189, 248, 0.3)',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            flexWrap: 'wrap',
                            gap: 10
                          }}>
                            <div>
                              <div style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--text)' }}>
                                Configurar Tempo Esperado:
                              </div>
                              <div style={{ fontSize: '.72rem', color: 'var(--text-muted)' }}>
                                Digite a duração exata desejada para o clipe (30s a 600s)
                              </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <input
                                type="number"
                                min={30}
                                max={600}
                                step={1}
                                value={maxClipDuration}
                                onChange={(e) => {
                                  const val = Math.max(15, Math.min(600, Number(e.target.value) || 0))
                                  setMaxClipDuration(val)
                                  setIsCustomDuration(true)
                                }}
                                style={{
                                  width: 85,
                                  padding: '6px 10px',
                                  borderRadius: 6,
                                  background: 'var(--bg, #0b0f19)',
                                  border: '1.5px solid var(--accent, #38bdf8)',
                                  color: 'var(--text, #fff)',
                                  fontSize: '.9rem',
                                  fontWeight: 700,
                                  textAlign: 'center'
                                }}
                              />
                              <span style={{ fontSize: '.8rem', color: 'var(--text-dim)', fontWeight: 600 }}>segundos</span>
                            </div>
                          </div>
                        )}
                      </div>

                      {maxClipDuration > 70 && (
                        <div style={{
                          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                          padding: '10px 12px', background: 'var(--surface-2)', borderRadius: 10, border: '1px solid var(--border)'
                        }}>
                          <div>
                            <div style={{ fontSize: '.82rem', fontWeight: 700 }}>
                              {splitLongClips ? `Fatiar em partes se passar de ${maxClipDuration}s` : `Manter 1 vídeo longo de até ${maxClipDuration}s`}
                            </div>
                            <div style={{ fontSize: '.72rem', color: 'var(--text-muted)' }}>
                              {splitLongClips
                                ? 'Gera Parte 1, Parte 2… divididas respeitando pausas de fala'
                                : `Mantém 1 vídeo longo contínuo de até ${formatDurationSec(maxClipDuration)} (ideal para TikTok e Reels)`}
                            </div>
                          </div>
                          <button
                            type="button"
                            className={`btn btn-xs ${splitLongClips ? 'btn-primary' : 'btn-outline'}`}
                            onClick={() => setSplitLongClips(!splitLongClips)}
                          >
                            {splitLongClips ? 'Dividir ✂️' : 'Vídeo Único 🎬'}
                          </button>
                        </div>
                      )}

                      <div className="choice-grid-2">
                        {/* Quantidade de clipes */}
                        <div style={{ padding: '10px 12px', background: 'var(--surface-2)', borderRadius: 10, border: '1px solid var(--border)' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <div>
                              <div style={{ fontSize: '.8rem', fontWeight: 700 }}>Quantidade de Clipes</div>
                              <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                                {autoClips ? 'IA gera todos os clímax (nota ≥ 7)' : `Limite fixo: ${maxClips} clipe(s)`}
                              </div>
                            </div>
                            <button
                              type="button"
                              className={`btn btn-xs ${autoClips ? 'btn-primary' : 'btn-outline'}`}
                              onClick={() => setAutoClips(!autoClips)}
                            >
                              {autoClips ? 'IA Decide 🤖' : 'Manual ⚙️'}
                            </button>
                          </div>
                          {!autoClips && (
                            <div style={{ marginTop: 8 }}>
                              <input
                                type="range"
                                min={1}
                                max={10}
                                value={maxClips}
                                onChange={e => setMaxClips(+e.target.value)}
                                style={{ width: '100%', accentColor: 'var(--primary)' }}
                              />
                            </div>
                          )}
                        </div>

                        {/* Jump Cut Inteligente */}
                        <div style={{ padding: '10px 12px', background: 'var(--surface-2)', borderRadius: 10, border: '1px solid var(--border)' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <div>
                              <div style={{ fontSize: '.8rem', fontWeight: 700 }}>Jump Cut Inteligente ⚡</div>
                              <div style={{ fontSize: '.71rem', color: 'var(--text-muted)' }}>
                                {jumpCut ? 'Remove silêncios (>0.5s) para retenção' : 'Mantém pausas originais'}
                              </div>
                            </div>
                            <button
                              type="button"
                              className={`btn btn-xs ${jumpCut ? 'btn-primary' : 'btn-outline'}`}
                              onClick={() => setJumpCut(!jumpCut)}
                            >
                              {jumpCut ? 'Ativo ⚡' : 'Off'}
                            </button>
                          </div>
                        </div>
                      </div>
                    </>
                  ) : (
                    <>
                      <div>
                        <div className="label" style={{ marginBottom: 8 }}>
                          <span>Duração de cada parte sequencial: <b style={{ color: 'var(--primary-lit)' }}>{formatDurationSec(parts)}</b></span>
                          <span style={{ fontSize: '.72rem', color: '#34d399', fontWeight: 600 }}>
                            💰 {parts >= 60 ? 'Monetiza no TikTok (+60s) e aceita no Reels' : 'Parte rápida'}
                          </span>
                        </div>
                        <div className="pill-row" style={{ flexWrap: 'wrap', gap: 6 }}>
                          {[
                            { s: 60,  l: '60s' },
                            { s: 68,  l: '💰 68s (Monetiza)' },
                            { s: 72,  l: '💰 72s (Recomendado)' },
                            { s: 80,  l: '💰 80s (Narrativa)' },
                            { s: 85,  l: '⏱️ 85s (Reels 90s)' },
                            { s: 90,  l: '⏱️ 90s (1m 30s)' },
                            { s: 120, l: '🎬 120s (2 min)' },
                            { s: 180, l: '🎬 180s (3 min)' },
                          ].map(({ s, l }) => (
                            <button
                              key={s}
                              type="button"
                              className={`pill ${parts === s && !isCustomSeqParts ? 'active' : ''}`}
                              onClick={() => {
                                setParts(s)
                                setIsCustomSeqParts(false)
                              }}
                            >
                              {l}
                            </button>
                          ))}
                          <button
                            type="button"
                            className={`pill ${isCustomSeqParts || ![60, 68, 72, 80, 85, 90, 120, 180].includes(parts) ? 'active' : ''}`}
                            onClick={() => setIsCustomSeqParts(true)}
                          >
                            ✏️ Outro tempo
                          </button>
                        </div>

                        {/* Campo para configurar tempo esperado para sequencial */}
                        {(isCustomSeqParts || ![60, 68, 72, 80, 85, 90, 120, 180].includes(parts)) && (
                          <div style={{
                            marginTop: 10,
                            padding: '10px 14px',
                            background: 'rgba(56, 189, 248, 0.05)',
                            borderRadius: 8,
                            border: '1px solid rgba(56, 189, 248, 0.3)',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            flexWrap: 'wrap',
                            gap: 10
                          }}>
                            <div>
                              <div style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--text)' }}>
                                Configurar Tempo Esperado por Parte:
                              </div>
                              <div style={{ fontSize: '.72rem', color: 'var(--text-muted)' }}>
                                Digite a duração exata desejada para cada parte (30s a 600s)
                              </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <input
                                type="number"
                                min={30}
                                max={600}
                                step={1}
                                value={parts}
                                onChange={(e) => {
                                  const val = Math.max(15, Math.min(600, Number(e.target.value) || 0))
                                  setParts(val)
                                  setIsCustomSeqParts(true)
                                }}
                                style={{
                                  width: 85,
                                  padding: '6px 10px',
                                  borderRadius: 6,
                                  background: 'var(--bg, #0b0f19)',
                                  border: '1.5px solid var(--accent, #38bdf8)',
                                  color: 'var(--text, #fff)',
                                  fontSize: '.9rem',
                                  fontWeight: 700,
                                  textAlign: 'center'
                                }}
                              />
                              <span style={{ fontSize: '.8rem', color: 'var(--text-dim)', fontWeight: 600 }}>segundos</span>
                            </div>
                          </div>
                        )}
                      </div>

                      <div>
                        <div className="label" style={{ marginBottom: 8 }}>
                          <span>Quantidade de Partes a Gerar</span>
                          <span style={{ fontSize: '.72rem', color: 'var(--text-dim)' }}>Corte inteligente nas pausas de voz (máx. 10 partes)</span>
                        </div>
                        <div className="pill-row">
                          {[
                            { v: 0, l: '🎬 Automático (Até 10 partes)' },
                            { v: 2, l: '2 partes' },
                            { v: 3, l: '3 partes' },
                            { v: 5, l: '5 partes' },
                            { v: 10, l: '10 partes' },
                          ].map(({ v, l }) => (
                            <button
                              key={v}
                              type="button"
                              className={`pill ${maxSeqParts === v ? 'active' : ''}`}
                              onClick={() => setMaxSeqParts(v)}
                            >
                              {l}
                            </button>
                          ))}
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}
            </section>

            {/* ── PASSO 3: DESTINO & AGENDAMENTO ────────────────── */}
            <section className="step-block">
              <div className="step-header">
                <div className="step-title-wrap">
                  <span className="step-number">3</span>
                  <div>
                    <h2 className="step-title">Destino & Publicação</h2>
                    <p className="step-sub">Publique automaticamente nas redes ou gere apenas para download local</p>
                  </div>
                </div>
              </div>

              {/* Publicar vs Apenas Baixar */}
              <div className="choice-grid-2" style={{ marginBottom: destinationMode === 'publish' ? 16 : 0 }}>
                <button
                  type="button"
                  className={`choice-card ${destinationMode === 'publish' ? 'selected' : ''}`}
                  onClick={() => setDestMode('publish')}
                >
                  <div className="choice-card-top">
                    <span>🚀 Publicar nas Redes</span>
                    <span className="badge badge-success" style={{ fontSize: '.62rem', padding: '1px 6px' }}>Automático</span>
                  </div>
                  <div className="choice-card-desc">
                    Envia os cortes prontos com título e copy viral para o Buffer Gateway (TikTok, Reels e Shorts).
                  </div>
                </button>

                <button
                  type="button"
                  className={`choice-card ${destinationMode === 'download_only' ? 'selected' : ''}`}
                  onClick={() => setDestMode('download_only')}
                >
                  <div className="choice-card-top">
                    <span>📥 Apenas Gerar & Baixar</span>
                  </div>
                  <div className="choice-card-desc">
                    Apenas renderiza os vídeos 9:16 para você assistir e baixar aqui na Galeria do Studio.
                  </div>
                </button>
              </div>

              {destinationMode === 'publish' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  {/* Destino Unificado / Seleção de Redes */}
                  <div style={{
                    padding: '12px 14px',
                    background: 'rgba(56, 189, 248, 0.05)',
                    border: '1px solid rgba(56, 189, 248, 0.2)',
                    borderRadius: 10,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 10
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <span style={{ fontSize: '1.4rem' }}>🚀</span>
                        <div>
                          <div style={{ fontSize: '.86rem', fontWeight: 700, color: 'var(--text)' }}>
                            Buffer Gateway (Multi-Rede Ativo)
                          </div>
                          <div style={{ fontSize: '.74rem', color: 'var(--text-muted)' }}>
                            Selecione as redes para publicação simultânea:
                          </div>
                        </div>
                      </div>
                      <span className="badge badge-success" style={{ fontSize: '.7rem' }}>
                        {platforms.length} {platforms.length === 1 ? 'rede ativa' : 'redes ativas'}
                      </span>
                    </div>

                    <div style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(135px, 1fr))',
                      gap: 8,
                      marginTop: 2
                    }}>
                      {BUFFER_CHANNELS.map(ch => {
                        const isSelected = platforms.includes(ch.id)
                        return (
                          <button
                            key={ch.id}
                            type="button"
                            onClick={() => togglePlatform(ch.id)}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                              padding: '8px 12px',
                              borderRadius: 8,
                              cursor: 'pointer',
                              border: isSelected
                                ? '1.5px solid var(--accent, #38bdf8)'
                                : '1px solid var(--border, rgba(255,255,255,0.08))',
                              background: isSelected
                                ? 'rgba(56, 189, 248, 0.15)'
                                : 'rgba(255, 255, 255, 0.02)',
                              color: isSelected ? 'var(--text)' : 'var(--text-muted)',
                              transition: 'all 0.15s ease',
                              fontWeight: isSelected ? 600 : 400,
                              fontSize: '.8rem'
                            }}
                          >
                            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                              <span>{ch.icon}</span>
                              <span>{ch.name}</span>
                            </span>
                            <span style={{
                              width: 16,
                              height: 16,
                              borderRadius: '50%',
                              display: 'inline-flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              fontSize: '.65rem',
                              fontWeight: 700,
                              background: isSelected ? 'var(--accent, #38bdf8)' : 'rgba(255,255,255,0.1)',
                              color: isSelected ? '#000' : 'var(--text-dim)'
                            }}>
                              {isSelected ? '✓' : ''}
                            </span>
                          </button>
                        )
                      })}
                    </div>
                  </div>

                  {/* Seletor de Perfil do Buffer Gateway */}
                  <div>
                    <div className="label" style={{ marginBottom: 6 }}>
                      <span>Perfil de Envio do Buffer</span>
                      <span style={{ fontSize: '.72rem', color: 'var(--text-dim)' }}>
                        Selecione a conta/marca de destino dos cortes
                      </span>
                    </div>
                    <div className="pill-row">
                      {bufferProfiles.map(p => {
                        const isSelected = bufferProfile === p.id
                        const icon = p.id.includes('bible') ? '✝️' : p.id.includes('atlas') ? '🌍' : '🚀'
                        return (
                          <button
                            key={p.id}
                            type="button"
                            className={`pill ${isSelected ? 'active' : ''}`}
                            onClick={() => selectBufferProfile(p.id)}
                            style={{ gap: 6, fontWeight: isSelected ? 700 : 500 }}
                          >
                            <span>{icon}</span>
                            <span>{p.name}</span>
                          </button>
                        )
                      })}
                    </div>
                  </div>

                  {/* Modo de Disparo */}
                  <div>
                    <div className="label" style={{ marginBottom: 6 }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                        <Clock size={13} /> Quando Publicar no Buffer
                      </span>
                    </div>
                    <div className="choice-grid-3">
                      {[
                        { id: 'shareNow',   l: '⚡ Imediato',      d: 'Publica assim que o corte finalizar' },
                        { id: 'addToQueue', l: '📥 Fila do Buffer', d: 'Entra no próximo horário da grade' },
                        { id: 'scheduled',  l: '📅 Agendado',      d: 'Data e hora exatas programadas' },
                      ].map(({ id, l, d }) => (
                        <button
                          key={id}
                          type="button"
                          className={`choice-card ${publishMode === id ? 'selected' : ''}`}
                          onClick={() => setPublishMode(id)}
                        >
                          <div className="choice-card-top">{l}</div>
                          <div className="choice-card-desc">{d}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {publishMode === 'scheduled' && (
                    <div style={{
                      padding: '12px 14px',
                      background: 'var(--surface-2)',
                      borderRadius: 10,
                      border: '1px solid var(--border)'
                    }}>
                      <label className="label" style={{ marginBottom: 6 }}>
                        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <Calendar size={14} /> Data e Hora do Disparo
                        </span>
                        <span style={{ fontSize: '.7rem', color: 'var(--text-dim)' }}>Convertido automaticamente para UTC</span>
                      </label>
                      <input
                        type="datetime-local"
                        className="input"
                        style={{ fontSize: '.86rem', padding: '9px 12px' }}
                        value={dueAt}
                        min={new Date().toISOString().slice(0, 16)}
                        onChange={e => setDueAt(e.target.value)}
                      />
                    </div>
                  )}
                </div>
              )}

              {/* ── Trava de Segurança: Aprovação Humana ── */}
              <div style={{
                marginTop: 14,
                padding: '11px 14px',
                background: 'rgba(56,189,248,0.06)',
                borderRadius: 10,
                border: '1px solid rgba(56,189,248,0.2)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12
              }}>
                <div>
                  <div style={{ fontSize: '.84rem', fontWeight: 600, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: 6 }}>
                    <ShieldCheck size={15} color="#38bdf8" /> Modo Aprovação Prévia (Human-in-the-Loop)
                  </div>
                  <div style={{ fontSize: '.74rem', color: 'var(--text-dim)', marginTop: 2 }}>
                    Renderiza os cortes e aguarda sua validação na galeria antes de publicar nas redes sociais.
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={requiresApproval}
                  onChange={e => setRequiresApproval(e.target.checked)}
                  style={{ width: 18, height: 18, accentColor: '#38bdf8', cursor: 'pointer' }}
                />
              </div>
            </section>

            {/* ── CTA PRINCIPAL ─────────────────────────────────── */}
            <button
              type="button"
              className="btn btn-cta"
              onClick={submit}
              disabled={!canSubmit}
            >
              {loading ? (
                <>
                  <RefreshCw size={18} style={{ animation: 'spin 1.2s linear infinite' }} />
                  {uploadPct > 0 ? `Enviando vídeo (${uploadPct}%)…` : 'Iniciando Pipeline IA…'}
                </>
              ) : (
                <>
                  <Send size={18} />
                  {destinationMode === 'publish' ? 'Processar & Publicar Cortes 9:16' : 'Processar & Gerar Cortes 9:16'}
                </>
              )}
            </button>
          </div>

          {/* ════════════════════════════════════════════════════════
              COLUNA DIREITA: LIVE 9:16 PREVIEW & ACTIVE PIPELINE
             ════════════════════════════════════════════════════════ */}
          <aside className="studio-sidebar" id="phone-preview">

            {/* ── Card 1: Simulador Smartphone 9:16 Ao Vivo ──────── */}
            <div className="phone-preview-card">
              <div style={{
                width: '100%', display: 'flex', alignItems: 'center',
                justifyContent: 'space-between', marginBottom: 12
              }}>
                <span style={{ fontSize: '.82rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Smartphone size={14} style={{ color: 'var(--primary-lit)' }} />
                  Preview 9:16 ao Vivo
                </span>
                <span className="badge badge-muted" style={{ fontSize: '.66rem' }}>
                  {aspectMode === 'fill' ? '📱 Tela Cheia' : aspectMode === 'screen_cam' ? '🖥️ Tela + Câmera' : aspectMode === 'split' ? '👥 Split Podcast' : (aspectMode === 'sport_fit' || aspectMode === 'sport') ? '⚽ Campo Aberto (16:9)' : aspectMode === 'sport_follow' ? '⚽ Seguir Jogada (4:3)' : '🌫️ Fundo Blur'}
                </span>
              </div>

              <div className={`phone-frame ${(aspectMode === 'blur' || aspectMode === 'sport_fit' || aspectMode === 'sport_follow' || aspectMode === 'sport') ? 'phone-blur-bars' : ''} ${aspectMode === 'split' ? 'phone-split-frame' : ''} ${aspectMode === 'screen_cam' ? 'phone-screencam-frame' : ''}`}>
                <div className="phone-scene-bg" />

                <div>
                  <div className="phone-notch" />
                  {enableHeadline && (
                    <div style={{
                      background: 'rgba(0,0,0,0.88)',
                      color: '#fff',
                      fontSize: '.58rem',
                      fontWeight: 800,
                      padding: '3px 6px',
                      textAlign: 'center',
                      borderBottom: '2px solid #eab308',
                      letterSpacing: '.3px',
                      textTransform: 'uppercase'
                    }}>
                      TÍTULO DO CORTE 🔥
                    </div>
                  )}
                  {enableHook ? (
                    <div className="phone-hook-banner">
                      {hookText.trim() || '🔥 GANCHO IA (PRIMEIROS 5S)'}
                    </div>
                  ) : (
                    <div style={{ height: enableHeadline ? 6 : 24 }} />
                  )}
                </div>

                <div className="phone-center-subject" style={{ transform: horizontalFlip ? 'scaleX(-1)' : 'none' }}>
                  <Film size={28} style={{ opacity: 0.65, color: 'var(--primary-lit)' }} />
                  <div style={{ fontSize: '.7rem', fontWeight: 700 }}>
                    {tab === 'highlights' ? 'Clímax IA Detectado' : 'Corte Sequencial'}
                  </div>
                  <div style={{ fontSize: '.63rem', color: 'var(--text-muted)' }}>
                    {tab === 'highlights' ? `${maxClipDuration}s` : `${parts}s por parte`}
                    {jumpCut && tab === 'highlights' ? ' • Jump Cut ⚡' : ''}
                  </div>
                </div>

                <div className="phone-sub-area">
                  {subtitleStyle === 'karaoke' && (
                    <div className="phone-sub-karaoke">
                      ESSE É O <span className="active-word">SEGREDO</span> VIRAL
                    </div>
                  )}
                  {subtitleStyle === 'simple' && (
                    <div className="phone-sub-simple">
                      Esse é o segredo para reter a audiência até o final
                    </div>
                  )}
                  {subtitleStyle === 'none' && (
                    <div style={{ fontSize: '.65rem', color: 'var(--text-dim)' }}>
                      (Sem legendas sobrepostas)
                    </div>
                  )}
                </div>

                {watermarkText.trim() && (
                  <div style={{
                    position: 'absolute',
                    bottom: 22,
                    right: 12,
                    fontSize: '.54rem',
                    color: 'rgba(255,255,255,0.75)',
                    fontWeight: 700,
                    textShadow: '0 1px 2px rgba(0,0,0,0.9)',
                    letterSpacing: '.3px',
                    pointerEvents: 'none'
                  }}>
                    {watermarkText.trim()}
                  </div>
                )}
              </div>

              {/* Resumo das specs ativas */}
              <div style={{
                width: '100%', marginTop: 14, display: 'flex',
                flexWrap: 'wrap', gap: 6, justifyContent: 'center'
              }}>
                <span className="badge badge-muted">1080×1920</span>
                <span className="badge badge-info" style={{ fontSize: '.64rem' }}>
                  {({
                    emotional: '🤝 Ajuda/Emoção',
                    debate: '🎙️ Debate',
                    general: '⚡ Geral',
                    educational: '📚 Educativo',
                    educativo_cc: '🌐 Educativo CC',
                    podcast_mesa: '🎙️ Podcast Mesa',
                    sicoob: '🏦 Sicoob',
                    lukai: '🎬 LukAI',
                    jon_vlogs: '🔥 Jon Vlogs',
                    robozinho19: '🤖 Robozinho19',
                    kiko_chicabana: '🎵 Kiko Chicabana',
                    rafa_junior: '⚽ Rafa & Junior',
                    nobre_investidor: '📈 Nobre Investidor',
                    befitway: '💪 BeFitWay',
                    achismos: '🧠 Achismos',
                    toguro_slimex: '💊 Toguro Slimex',
                    podpah_realoficial: '🎙️ Podpah',
                    ai_predictions: '🤖 AI Predictions',
                  }[nichePreset] || nichePreset || '⚡ Geral')}
                </span>
                <span className="badge badge-muted">
                  {subtitleStyle === 'karaoke' ? '🎤 Karaokê' : subtitleStyle === 'simple' ? '💬 Simples' : '🚫 S/ Legenda'}
                </span>
                <span className="badge badge-muted">
                  {destinationMode === 'publish' ? '🚀 Auto-Post' : '📥 Download'}
                </span>
                {enableBgm && <span className="badge badge-warn" style={{ fontSize: '.62rem' }}>🎵 BGM Neutro</span>}
                {speedBoost > 1.0 && <span className="badge badge-info" style={{ fontSize: '.62rem' }}>⚡ 1.03x</span>}
                {enableHeadline && <span className="badge badge-muted" style={{ fontSize: '.62rem' }}>🏷️ Headline</span>}
                {horizontalFlip && <span className="badge badge-info" style={{ fontSize: '.62rem' }}>🪞 Flip</span>}
                {watermarkText.trim() && <span className="badge badge-muted" style={{ fontSize: '.62rem' }}>✍️ {watermarkText.trim()}</span>}
              </div>
            </div>

            {/* ── Card 2: Rastreador Ao Vivo (quando há job ativo) ── */}
            {activeRunningJob && (
              <div className="card" style={{ padding: 18, borderColor: 'rgba(124, 58, 237, 0.4)' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
                  <div>
                    <div style={{ fontSize: '.84rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: 6 }}>
                      <RefreshCw size={13} style={{ color: 'var(--primary-lit)', animation: 'spin 2s linear infinite' }} />
                      Pipeline em Execução
                    </div>
                    <code style={{ fontSize: '.7rem', color: 'var(--text-dim)', fontFamily: 'var(--font-mono)' }}>
                      Job #{activeRunningJob.job_id.slice(0, 8)}
                    </code>
                  </div>
                  <span className={`badge ${(STATUS_META[activeRunningJob.status] || STATUS_META.queued).cls}`}>
                    {(STATUS_META[activeRunningJob.status] || STATUS_META.queued).label}
                  </span>
                </div>

                <div className="progress-track" style={{ marginBottom: 12 }}>
                  <div className="progress-bar" style={{ width: `${PROGRESS[activeRunningJob.status] || 15}%` }} />
                </div>

                <div className="pipeline-stepper">
                  {PIPELINE_STEPS.map(s => {
                    const curStep = (STATUS_META[activeRunningJob.status] || STATUS_META.queued).step
                    const isDone = curStep > s.num
                    const isActive = curStep === s.num
                    return (
                      <div key={s.num} className={`pipeline-step ${isActive ? 'active' : ''} ${isDone ? 'done' : ''}`}>
                        <div className="pipeline-dot">
                          {isDone ? '✓' : s.num}
                        </div>
                        <span>{s.label}</span>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

          </aside>
        </div>

        {/* ════════════════════════════════════════════════════════════
            GALERIA DE CLIPES & HISTÓRICO DE JOBS
           ════════════════════════════════════════════════════════════ */}
        <section style={{ marginTop: 36 }}>
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
            flexWrap: 'wrap', gap: 12, marginBottom: 16
          }}>
            <div>
              <h2 style={{ fontSize: '1.2rem', fontWeight: 800 }}>
                Galeria de Clipes & Processamentos ({jobs.length})
              </h2>
              <p style={{ fontSize: '.8rem', color: 'var(--text-muted)' }}>
                Assista aos cortes 9:16 gerados, copie a legenda viral da IA ou baixe cada parte
              </p>
            </div>

            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <input
                type="search"
                className="input"
                placeholder="Buscar por título ou ID…"
                aria-label="Buscar cortes por título ou ID"
                value={jobSearch}
                onChange={e => setJobSearch(e.target.value)}
                style={{ width: 210, padding: '6px 10px', fontSize: '.78rem' }}
              />
              <div className="pill-row">
                {[
                  { id: 'all',    label: `Todos (${jobs.length})` },
                  { id: 'done',   label: `Concluídos (${jobs.filter(j => j.status === 'done').length})` },
                  { id: 'active', label: `Em Andamento (${jobs.filter(j => !['done', 'failed', 'cancelled'].includes(j.status)).length})` },
                  { id: 'failed', label: `Falhas (${jobs.filter(j => ['failed', 'cancelled'].includes(j.status)).length})` },
                ].map(f => (
                  <button
                    key={f.id}
                    type="button"
                    className={`pill ${jobFilter === f.id ? 'active' : ''}`}
                    onClick={() => setJobFilter(f.id)}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => fetchJobs(false)}
              >
                <RefreshCw size={13} className={jobsLoading ? 'spin' : ''} /> Atualizar
              </button>
            </div>
          </div>

          {jobsError && (
            <div className="error-banner" role="alert" style={{ marginBottom: 14 }}>
              <span>{jobsError}</span>
              <button type="button" className="btn btn-outline btn-xs" onClick={() => fetchJobs(false)}>
                Tentar novamente
              </button>
            </div>
          )}

          {jobsLoading ? (
            <div className="jobs-grid" aria-busy="true" aria-label="Carregando histórico de vídeos">
              {[1, 2, 3].map(n => (
                <div key={n} className="job-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div className="skeleton" style={{ height: 20, width: '42%' }} />
                  <div className="skeleton" style={{ height: 14, width: '75%' }} />
                  <div className="skeleton" style={{ height: 8, width: '100%' }} />
                </div>
              ))}
            </div>
          ) : filteredJobs.length === 0 ? (
            <div className="card" style={{ textAlign: 'center', padding: 40, color: 'var(--text-muted)' }}>
              <Film size={32} style={{ opacity: 0.4, marginBottom: 8 }} />
              <div style={{ fontWeight: 700, color: 'var(--text)' }}>Nenhum corte encontrado neste filtro</div>
              <div style={{ fontSize: '.8rem', marginTop: 4 }}>
                Cole um link do YouTube/Drive ou envie um vídeo acima para criar seus primeiros cortes 9:16.
              </div>
            </div>
          ) : (
            <div className="jobs-grid">
              {filteredJobs.map(job => {
                const meta = STATUS_META[job.status] || STATUS_META.queued
                const pct = PROGRESS[job.status] || 0
                const isRunning = !['done', 'failed', 'cancelled'].includes(job.status)
                const outputs = job.output_files || []
                const activeClipIndex = selectedClipIdx[job.job_id] || 0
                const currentVideoUrl = outputs[activeClipIndex] || outputs[0]

                return (
                  <div key={job.job_id} className="job-card">
                    {/* Header do Job Card */}
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        <span className={`badge ${meta.cls}`}>
                          {job.status === 'done' && <CheckCircle2 size={12} />}
                          {job.status === 'failed' && <AlertCircle size={12} />}
                          {meta.label}
                        </span>

                        <code style={{ fontSize: '.74rem', color: 'var(--text-dim)', fontFamily: 'var(--font-mono)' }}>
                          #{job.job_id.slice(0, 8)}
                        </code>

                        {job.channel_name && (
                          <span className="badge badge-info" title={job.channel_handle || ''}>
                            🎙️ {job.channel_name}
                          </span>
                        )}

                        {job.cut_mode && (
                          <span className="badge badge-muted">
                            {String(job.cut_mode).includes('highlight') ? '⚡ IA Highlights' : '✂️ Sequencial'}
                          </span>
                        )}

                        {job.status === 'done' && (
                          <span className="badge badge-success" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                            💰 Monetizável (+60s)
                          </span>
                        )}

                        {job.approval_status === 'pending' ? (
                          <select
                            value={job.buffer_profile || 'clipe-que-vale'}
                            onChange={(e) => handleUpdateBufferProfile(job.job_id, e.target.value)}
                            disabled={actionLoadingId === job.job_id}
                            style={{
                              fontSize: '.68rem',
                              padding: '2px 6px',
                              height: 24,
                              borderRadius: 6,
                              background: 'rgba(56, 189, 248, 0.12)',
                              color: '#38bdf8',
                              border: '1px solid rgba(56, 189, 248, 0.3)',
                              fontWeight: 600,
                              cursor: 'pointer',
                              outline: 'none',
                            }}
                            title="Trocar perfil Buffer de envio deste vídeo"
                          >
                            {bufferProfiles.map(p => (
                              <option key={p.id} value={p.id} style={{ background: '#0f172a', color: '#fff' }}>
                                {p.id.includes('bible') ? '✝️' : p.id.includes('atlas') ? '🌍' : '🚀'} {p.name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          job.buffer_profile && (
                            <span className="badge badge-info" title="Perfil Buffer de Destino">
                              {job.buffer_profile.includes('bible') ? '✝️' : job.buffer_profile.includes('atlas') ? '🌍' : '🚀'} {job.buffer_profile}
                            </span>
                          )
                        )}

                        {job.approval_status === 'pending' ? (
                          <div style={{ display: 'inline-flex', alignItems: 'center', background: 'rgba(255,255,255,0.05)', borderRadius: 6, padding: '2px 3px', border: '1px solid rgba(255,255,255,0.1)', gap: 3 }}>
                            <button
                              type="button"
                              className="btn btn-xs"
                              style={{
                                fontSize: '.68rem',
                                padding: '2px 7px',
                                minHeight: 'unset',
                                height: 22,
                                background: (!job.publish_mode || job.publish_mode === 'shareNow') ? '#f59e0b' : 'transparent',
                                color: (!job.publish_mode || job.publish_mode === 'shareNow') ? '#000' : 'var(--text-dim, #94a3b8)',
                                fontWeight: (!job.publish_mode || job.publish_mode === 'shareNow') ? 700 : 500,
                                borderRadius: 4,
                                border: 'none',
                              }}
                              disabled={actionLoadingId === job.job_id}
                              onClick={() => handleUpdatePublishMode(job.job_id, 'shareNow')}
                              title="Disparar imediatamente para as redes após aprovação"
                            >
                              ⚡ Imediato
                            </button>
                            <button
                              type="button"
                              className="btn btn-xs"
                              style={{
                                fontSize: '.68rem',
                                padding: '2px 7px',
                                minHeight: 'unset',
                                height: 22,
                                background: job.publish_mode === 'addToQueue' ? '#38bdf8' : 'transparent',
                                color: job.publish_mode === 'addToQueue' ? '#000' : 'var(--text-dim, #94a3b8)',
                                fontWeight: job.publish_mode === 'addToQueue' ? 700 : 500,
                                borderRadius: 4,
                                border: 'none',
                              }}
                              disabled={actionLoadingId === job.job_id}
                              onClick={() => handleUpdatePublishMode(job.job_id, 'addToQueue')}
                              title="Colocar na fila de agendamento automático do Buffer"
                            >
                              📥 Fila Buffer
                            </button>
                          </div>
                        ) : (
                          <>
                            {job.publish_mode === 'addToQueue' && (
                              <span className="badge badge-info">📥 Fila Buffer</span>
                            )}
                            {job.publish_mode === 'scheduled' && (
                              <span className="badge badge-warn">
                                📅 {job.due_at ? new Date(job.due_at).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : 'Agendado'}
                              </span>
                            )}
                            {(!job.publish_mode || job.publish_mode === 'shareNow') && (
                              <span className="badge badge-muted">⚡ Disparo Imediato</span>
                            )}
                          </>
                        )}

                        {job.created_at && (
                          <span style={{ fontSize: '.72rem', color: 'var(--text-dim)' }}>
                            {new Date(job.created_at).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}
                          </span>
                        )}
                      </div>

                      {/* Ações de Aprovação / Execução / Cancelamento */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        {job.status === 'done' && (
                          <>
                            {job.approval_status === 'pending' && (
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                <span className="badge badge-warn" style={{ gap: 4 }}>
                                  <Clock size={11} /> Aguardando Aprovação
                                </span>
                                <button
                                  type="button"
                                  className="btn btn-xs"
                                  style={{
                                    background: job.publish_mode === 'addToQueue' ? '#0284c7' : '#10b981',
                                    color: '#fff',
                                    gap: 5,
                                    padding: '4px 10px',
                                    fontWeight: 600,
                                  }}
                                  disabled={actionLoadingId === job.job_id || (outputs.length > 0 && getSelectedClipsForJob(job).length === 0)}
                                  onClick={() => handlePublishJob(job.job_id, job.publish_mode, outputs.length > 1 ? getSelectedClipsForJob(job) : null)}
                                >
                                  <Send size={12} /> {
                                    actionLoadingId === job.job_id
                                      ? 'Publicando…'
                                      : `${job.publish_mode === 'addToQueue' ? 'Aprovar & Enfileirar' : 'Aprovar & Publicar'}${outputs.length > 1 ? ` (${getSelectedClipsForJob(job).length}/${outputs.length})` : ''}`
                                  }
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-outline btn-xs"
                                  style={{ color: '#f87171', borderColor: 'rgba(239, 68, 68, 0.3)' }}
                                  onClick={() => handleRejectJob(job.job_id)}
                                >
                                  Rejeitar
                                </button>
                              </div>
                            )}
                            {job.approval_status === 'published' && (
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                                <span className="badge badge-success">🚀 Publicado</span>
                                {confirmKillJob === job.job_id ? (
                                  <div style={{ display: 'flex', alignItems: 'center', gap: 4, background: 'rgba(239,68,68,0.1)', padding: '2px 6px', borderRadius: 6, border: '1px solid rgba(239,68,68,0.3)' }}>
                                    <span style={{ fontSize: '.7rem', color: '#f87171', fontWeight: 600 }}>Excluir das redes?</span>
                                    <button
                                      type="button"
                                      className="btn btn-xs"
                                      style={{ background: '#ef4444', color: '#fff' }}
                                      disabled={actionLoadingId === job.job_id}
                                      onClick={() => handleKillJob(job.job_id)}
                                    >
                                      Sim, Kill!
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-outline btn-xs"
                                      onClick={() => setConfirmKillJob(null)}
                                    >
                                      Não
                                    </button>
                                  </div>
                                ) : (
                                  <button
                                    type="button"
                                    className="btn btn-xs"
                                    style={{ background: 'rgba(239,68,68,0.15)', color: '#f87171', border: '1px solid rgba(239,68,68,0.3)', gap: 4 }}
                                    onClick={() => setConfirmKillJob(job.job_id)}
                                    title="Excluir imediatamente das plataformas conectadas"
                                  >
                                    🛑 Kill Switch
                                  </button>
                                )}
                              </div>
                            )}
                            {job.approval_status === 'removed_by_takedown' && (
                              <span className="badge badge-danger">🛑 Removido (Kill Switch)</span>
                            )}
                            {job.approval_status === 'rejected' && (
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                                <span className="badge badge-danger">🚫 Rejeitado</span>
                                {outputs.length > 0 && (
                                  <button
                                    type="button"
                                    className="btn btn-xs"
                                    style={{
                                      background: '#0284c7',
                                      color: '#fff',
                                      gap: 4,
                                      padding: '4px 9px',
                                      fontWeight: 600,
                                    }}
                                    disabled={actionLoadingId === job.job_id || getSelectedClipsForJob(job).length === 0}
                                    onClick={() => handlePublishJob(job.job_id, job.publish_mode, outputs.length > 1 ? getSelectedClipsForJob(job) : null)}
                                    title="Publicar cortes selecionados deste job"
                                  >
                                    <Send size={11} /> {
                                      actionLoadingId === job.job_id
                                        ? 'Enviando…'
                                        : `Enviar Selecionados${outputs.length > 1 ? ` (${getSelectedClipsForJob(job).length}/${outputs.length})` : ''}`
                                    }
                                  </button>
                                )}
                              </div>
                            )}
                          </>
                        )}

                        {isRunning && (
                          <>
                            {confirmCancelId === job.job_id ? (
                              <>
                                <span style={{ fontSize: '.74rem', color: '#f87171', fontWeight: 600 }}>Confirmar parada?</span>
                                <button
                                  type="button"
                                  className="btn btn-xs"
                                  style={{ background: 'var(--danger)', color: '#fff' }}
                                  onClick={() => cancelJob(job.job_id)}
                                >
                                  Sim, parar
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-outline btn-xs"
                                  onClick={() => setConfirmCancelId(null)}
                                >
                                  Não
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-outline btn-xs"
                                style={{ color: '#f87171', borderColor: 'rgba(239, 68, 68, 0.35)' }}
                                onClick={() => setConfirmCancelId(job.job_id)}
                              >
                                <Trash2 size={12} /> Parar Job
                              </button>
                            )}
                          </>
                        )}

                        {!isRunning && (
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            disabled={reprocessingJobId === job.job_id}
                            onClick={() => reprocessJob(job.job_id)}
                            title="Reprocessar este job novamente"
                          >
                            <RefreshCw size={12} className={reprocessingJobId === job.job_id ? 'spin' : ''} />
                            {reprocessingJobId === job.job_id ? 'Reprocessando...' : 'Reprocessar'}
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Vídeo / Link de Origem */}
                    {(job.source_url || job.source_title) && (
                      <div style={{
                        marginTop: 8,
                        padding: '6px 10px',
                        background: 'rgba(255,255,255,0.03)',
                        border: '1px solid rgba(255,255,255,0.08)',
                        borderRadius: 6,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        flexWrap: 'wrap',
                        fontSize: '.74rem',
                        color: 'var(--text-muted)',
                      }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0, flex: 1 }}>
                          {job.source_title && (
                            <div style={{ fontWeight: 700, color: 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={job.source_title}>
                              📹 {job.source_title}
                            </div>
                          )}
                          {job.source_url && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                              <span style={{ fontWeight: 600, color: 'var(--text-dim)', whiteSpace: 'nowrap' }}>
                                🔗 Origem{job.channel_name ? ` (${job.channel_name})` : ''}:
                              </span>
                              {/^https?:\/\//i.test(job.source_url) ? (
                                <a
                                  href={job.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  style={{ color: '#38bdf8', textDecoration: 'underline', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                                  title={job.source_url}
                                >
                                  {job.source_url}
                                </a>
                              ) : (
                                <span style={{ color: 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={job.source_url}>
                                  📁 {job.source_url.split(/[/\\]/).pop()}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                        {job.source_url && /^https?:\/\//i.test(job.source_url) && (
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            style={{ padding: '2px 7px', fontSize: '.66rem', display: 'inline-flex', alignItems: 'center', gap: 4, flexShrink: 0 }}
                            onClick={() => copyToClipboard(job.source_url, `src-${job.job_id}`)}
                            title="Copiar link do vídeo original"
                          >
                            {copiedId === `src-${job.job_id}` ? <Check size={10} /> : <Copy size={10} />}
                            {copiedId === `src-${job.job_id}` ? 'Link Copiado!' : 'Copiar Link'}
                          </button>
                        )}
                      </div>
                    )}

                    {/* Título ou Gancho se disponível */}
                    {(job.generated_title || job.hook_text) && (
                      <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                        {job.generated_title && (
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                            <span style={{ fontSize: '.92rem', fontWeight: 700, color: 'var(--text)' }}>
                              🎬 {job.generated_title}
                            </span>
                            <button
                              type="button"
                              className="btn btn-outline btn-xs"
                              style={{ padding: '2px 8px', fontSize: '.68rem', display: 'inline-flex', alignItems: 'center', gap: 4 }}
                              onClick={() => copyToClipboard(job.generated_title, `title-${job.job_id}`)}
                              title="Copiar apenas o título limpo"
                            >
                              {copiedId === `title-${job.job_id}` ? <Check size={11} /> : <Copy size={11} />}
                              {copiedId === `title-${job.job_id}` ? 'Título Copiado!' : 'Copiar Título'}
                            </button>
                          </div>
                        )}
                        {job.hook_text && (
                          <span className="badge badge-warn" style={{ fontSize: '.72rem' }}>
                            🔥 Gancho: "{job.hook_text}"
                          </span>
                        )}
                        {(job.niche_preset === 'achismos_tv' || (job.caption && job.caption.includes('#achismostv'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '6px 10px',
                            background: 'rgba(234, 179, 8, 0.1)',
                            border: '1px solid rgba(234, 179, 8, 0.3)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#fef08a',
                            lineHeight: 1.3
                          }}>
                            ⚠️ <strong>Regra AchismosTV:</strong> No Instagram, marque <strong>@achismostv</strong> e adicione obrigatoriamente como <strong>Colaborador (Collab)</strong>. Tarja motion inserida automaticamente.
                          </div>
                        )}
                        {(job.niche_preset === 'befitway' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#befitway'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(16, 185, 129, 0.1)',
                            border: '1px solid rgba(16, 185, 129, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#a7f3d0',
                            lineHeight: 1.35
                          }}>
                            🥗 <strong>Auditoria BeFitWay:</strong> Use apenas vídeos oficiais do acervo AutoClipper, <strong>PROIBIDO Collab no Instagram</strong> (postagem individual), siga <strong>@befitway</strong> (IG/TK) e <strong>@BeFitWay</strong> (YT). CPM: IG R$ 2,50 | TK/YT R$ 2,00.
                          </div>
                        )}
                        {(job.niche_preset === 'nobre_investidor' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#nobreinvestidor'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(16, 185, 129, 0.1)',
                            border: '1px solid rgba(16, 185, 129, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#a7f3d0',
                            lineHeight: 1.35
                          }}>
                            📈 <strong>Auditoria Nobre Investidor:</strong> Confirme que o <strong>Rafael aparece visualmente</strong> no clipe (proibido só áudio/convidado), siga <strong>@umnobreinvestidor</strong> (IG) e <strong>@nobreinvestidor</strong> (YT), evite títulos sensacionalistas/promessas de lucro e não reposte o mesmo clipe na mesma conta.
                          </div>
                        )}
                        {(job.niche_preset === 'sicoob' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#sicoob'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(0, 174, 157, 0.1)',
                            border: '1px solid rgba(0, 174, 157, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#99f6e4',
                            lineHeight: 1.35
                          }}>
                            💚 <strong>Auditoria Sicoob:</strong> Motion oficial (10s) e paleta <strong>#00AE9D</strong> aplicados automaticamente. Siga <strong>@sicoob</strong>, mantenha o CTA <code>Assista o vídeo completo no canal do Sicoob</code> e nunca use "banco", "cooperativa de crédito" ou "a Sicoob".
                          </div>
                        )}
                        {(job.niche_preset === 'podpah_realoficial' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#realoficial'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(245, 158, 11, 0.1)',
                            border: '1px solid rgba(245, 158, 11, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#fde68a',
                            lineHeight: 1.35
                          }}>
                            🎙️ <strong>Auditoria Podpah 4.0 (Real Oficial):</strong> Mantenha <code>#realoficial</code> na descrição, confirme que episódio e corte são de <strong>2026+</strong>, deixe conta/métricas públicas e registre no painel Real Oficial com <strong>&lt; 1M views</strong> (Discord/WhatsApp obrigatórios).
                          </div>
                        )}
                        {job.niche_preset === 'ai_predictions_2027' && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(99, 102, 241, 0.1)',
                            border: '1px solid rgba(99, 102, 241, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#c7d2fe',
                            lineHeight: 1.35
                          }}>
                            🤖 <strong>Auditoria AI Predictions 2027 (Real Oficial):</strong> Confira legenda <strong>100% em português</strong>, contexto fiel à live, <strong>proibido Collab próprio</strong>, curtidas/comentários públicos e registre o link no painel Real Oficial no mesmo dia (TikTok, IG, YT ou X; sem Kwai).
                          </div>
                        )}
                        {(job.niche_preset === 'jon_vlogs' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#jonvlogs'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(83, 252, 24, 0.1)',
                            border: '1px solid rgba(83, 252, 24, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#bbf7d0',
                            lineHeight: 1.35
                          }}>
                            🎬 <strong>Auditoria Jon Vlogs (Cut.Pro):</strong> Confirme <code>kick.com/jonvlogs</code> legível na tela e <code>#cutpro #jonvlogs</code> na legenda. <strong>Proibido:</strong> antigos relacionamentos do Jon, cassinos/afiliados/links promocionais ou carrossel. Deixe o vídeo público e conectado na Cut.Pro até o fim da apuração.
                          </div>
                        )}
                        {(job.niche_preset === 'robozinho19' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#robozinho19'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(83, 252, 24, 0.1)',
                            border: '1px solid rgba(83, 252, 24, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#bbf7d0',
                            lineHeight: 1.35
                          }}>
                            🎮 <strong>Auditoria Robozinho19 (Cut.Pro):</strong> Confirme duração ≥ 15s, <code>kick.com/robozinho19</code> legível na tela, <code>#publi</code> no começo da legenda/título e marcação correta por rede (TikTok: <code>@michael19robozinho</code> | YouTube: <code>@m19robozinho</code> + <code>#cutpro #robozinho19</code>).
                          </div>
                        )}
                        {(job.niche_preset === 'kiko_chicabana' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#kikochicabanaexclusive'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(249, 115, 22, 0.1)',
                            border: '1px solid rgba(249, 115, 22, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#fed7aa',
                            lineHeight: 1.35
                          }}>
                            🎶 <strong>Auditoria Kiko Chicabana Exclusive (Cut.Pro):</strong> Confirme duração entre 15s e 90s (ideal 30s–90s), identificação do DVD na tela sem marca d'água/CTA externo, áudio oficial limpo, <code>#publi</code> no início e tags/menções (<code>#cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana</code>). Sem Collab no IG.
                          </div>
                        )}
                        {(job.niche_preset === 'perfeitos_mentirosos' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#perfeitosmentirosos'))) && (
                          <div style={{
                            marginTop: 6,
                            padding: '7px 10px',
                            background: 'rgba(14, 165, 233, 0.1)',
                            border: '1px solid rgba(14, 165, 233, 0.35)',
                            borderRadius: 6,
                            fontSize: '.74rem',
                            color: '#bae6fd',
                            lineHeight: 1.35
                          }}>
                            🎬 <strong>Auditoria Perfeitos Mentirosos (Prime Video):</strong> Confirme cena elegível do AutoClipper com <strong>dublagem PT-BR</strong>, duração <strong>15s–2m</strong>, ordem cronológica fiel, sem marcar elenco e sem música externa. Legenda com <code>Perfeitos Mentirosos</code> + CTA Prime Video + <code>#PerfeitosMentirosos #PrimeVideo #ad</code> (TK/IG: <code>@primevideobr</code> | YT: <code>@PrimeVideoBR</code>). Siga o perfil oficial e guarde os prints de Analytics.
                          </div>
                        )}
                      </div>
                    )}

                    {/* Barra de progresso para jobs em andamento */}
                    {isRunning && (
                      <div style={{ marginTop: 12 }}>
                        <div className="progress-track">
                          <div className="progress-bar" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    )}

                    {/* Mensagem de erro para jobs com falha */}
                    {(job.status === 'failed' || job.status === 'cancelled') && (
                      <div style={{
                        marginTop: 10, padding: '10px 12px',
                        background: 'rgba(239, 68, 68, 0.08)',
                        border: '1px solid rgba(239, 68, 68, 0.25)',
                        borderRadius: 8, fontSize: '.78rem', color: '#fca5a5'
                      }}>
                        ❌ {job.error_message || 'Processamento interrompido.'}
                      </div>
                    )}

                    {/* Galeria de Clipes & Copy IA quando concluído */}
                    {job.status === 'done' && outputs.length > 0 && (
                      <div className="job-output-layout">
                        {/* Player 9:16 */}
                        <div>
                          <video
                            key={currentVideoUrl}
                            src={currentVideoUrl}
                            controls
                            playsInline
                            preload="metadata"
                            className="job-video-player"
                          />
                        </div>

                        {/* Partes, Downloads e Copy Viral */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                          <div>
                            <div className="label" style={{ marginBottom: 6 }}>
                              <span>Clipes Gerados ({outputs.length})</span>
                              <span style={{ fontSize: '.72rem', color: '#34d399', fontWeight: 600 }}>
                                💰 9:16 HD • Elegível para Monetização TikTok (+60s)
                              </span>
                            </div>
                            <div className="pill-row">
                              {outputs.map((fileUrl, idx) => (
                                <button
                                  key={fileUrl}
                                  type="button"
                                  className={`pill ${activeClipIndex === idx ? 'active' : ''}`}
                                  onClick={() => setSelectedClipIdx(prev => ({ ...prev, [job.job_id]: idx }))}
                                >
                                  <Play size={11} style={{ marginRight: 4, display: 'inline' }} />
                                  Parte {idx + 1}
                                </button>
                              ))}
                            </div>
                            {job.status === 'done' && job.approval_status !== 'published' && job.approval_status !== 'removed_by_takedown' && outputs.length > 1 && (
                              <div style={{ marginTop: 8, padding: '8px 10px', background: 'rgba(16, 185, 129, 0.06)', border: '1px solid rgba(16, 185, 129, 0.25)', borderRadius: 8 }}>
                                <div style={{ fontSize: '.72rem', fontWeight: 700, color: '#34d399', marginBottom: 6 }}>
                                  ✅ Selecionar cortes para enviar ({getSelectedClipsForJob(job).length}/{outputs.length}):
                                </div>
                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                                  {outputs.map((fileUrl, idx) => {
                                    const checked = getSelectedClipsForJob(job).includes(idx)
                                    return (
                                      <label
                                        key={`sel-${fileUrl}`}
                                        style={{
                                          display: 'inline-flex',
                                          alignItems: 'center',
                                          gap: 5,
                                          fontSize: '.74rem',
                                          padding: '3px 8px',
                                          borderRadius: 6,
                                          cursor: 'pointer',
                                          background: checked ? 'rgba(16, 185, 129, 0.16)' : 'rgba(255,255,255,0.04)',
                                          border: `1px solid ${checked ? 'rgba(16, 185, 129, 0.45)' : 'rgba(255,255,255,0.1)'}`,
                                          color: checked ? '#ecfdf5' : 'var(--text-muted)',
                                        }}
                                      >
                                        <input
                                          type="checkbox"
                                          checked={checked}
                                          onChange={() => togglePublishClip(job, idx)}
                                          style={{ accentColor: '#10b981', cursor: 'pointer' }}
                                        />
                                        Parte {idx + 1}
                                      </label>
                                    )
                                  })}
                                </div>
                              </div>
                            )}
                          </div>

                          {/* Botões de Download */}
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                            <a
                              href={currentVideoUrl}
                              download
                              className="btn btn-primary btn-sm"
                              style={{ textDecoration: 'none' }}
                            >
                              <Download size={14} />
                              Baixar Parte {activeClipIndex + 1} (.MP4)
                            </a>
                            {outputs.length > 1 && outputs.map((fileUrl, idx) => (
                              idx !== activeClipIndex && (
                                <a
                                  key={fileUrl}
                                  href={fileUrl}
                                  download
                                  className="btn btn-outline btn-sm"
                                  style={{ textDecoration: 'none' }}
                                >
                                  <Download size={13} /> Parte {idx + 1}
                                </a>
                              )
                            ))}
                          </div>

                          {/* Copy / Legenda gerada pela IA */}
                          {job.generated_caption && (() => {
                            const fullComplianceText = buildFullComplianceCaption(job, activeClipIndex, outputs.length)
                            const isEditing = editingCaptionJobId === job.job_id

                            return (
                              <div>
                                <div className="label" style={{ marginBottom: 6, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                  <span>Legenda Completa com Créditos & Link — {outputs.length > 1 ? `Parte ${activeClipIndex + 1}` : 'Geral'}</span>
                                  <div style={{ display: 'flex', gap: 6 }}>
                                    {!isEditing ? (
                                      <>
                                        <button
                                          type="button"
                                          className="btn btn-outline btn-xs"
                                          onClick={() => handleStartEditCaption(job, fullComplianceText)}
                                          title="Editar legenda e hashtags de contexto"
                                        >
                                          <Edit2 size={11} /> Editar
                                        </button>
                                        {(job.niche_preset === 'perfeitos_mentirosos' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#perfeitosmentirosos'))) ? (
                                          <>
                                            <button
                                              type="button"
                                              className="btn btn-primary btn-xs"
                                              onClick={() => copyToClipboard(formatPerfeitosMentirososCaption(fullComplianceText, 'tiktok'), `${job.job_id}-pm-tk`)}
                                              title="Copiar legenda TikTok/IG com #PerfeitosMentirosos #PrimeVideo #ad @primevideobr"
                                            >
                                              {copiedId === `${job.job_id}-pm-tk` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-pm-tk` ? 'TK/IG Copiado!' : 'Copiar TK/IG (@primevideobr)'}
                                            </button>
                                            <button
                                              type="button"
                                              className="btn btn-outline btn-xs"
                                              onClick={() => copyToClipboard(formatPerfeitosMentirososCaption(fullComplianceText, 'youtube'), `${job.job_id}-pm-yt`)}
                                              title="Copiar legenda YouTube com #PerfeitosMentirosos #PrimeVideo #ad @PrimeVideoBR"
                                            >
                                              {copiedId === `${job.job_id}-pm-yt` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-pm-yt` ? 'YT Copiado!' : 'Copiar YT (@PrimeVideoBR)'}
                                            </button>
                                          </>
                                        ) : (job.niche_preset === 'robozinho19' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#robozinho19'))) ? (
                                          <>
                                            <button
                                              type="button"
                                              className="btn btn-primary btn-xs"
                                              onClick={() => copyToClipboard(formatRobozinhoCaption(fullComplianceText, 'tiktok'), `${job.job_id}-rbz-tk`)}
                                              title="Copiar legenda TikTok com #publi #cutpro #robozinho19 @michael19robozinho"
                                            >
                                              {copiedId === `${job.job_id}-rbz-tk` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-rbz-tk` ? 'TikTok Copiado!' : 'Copiar TikTok (@michael19robozinho)'}
                                            </button>
                                            <button
                                              type="button"
                                              className="btn btn-outline btn-xs"
                                              onClick={() => copyToClipboard(formatRobozinhoCaption(fullComplianceText, 'youtube'), `${job.job_id}-rbz-yt`)}
                                              title="Copiar legenda YouTube com #publi #cutpro #robozinho19 @m19robozinho"
                                            >
                                              {copiedId === `${job.job_id}-rbz-yt` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-rbz-yt` ? 'YT Copiado!' : 'Copiar YT (@m19robozinho)'}
                                            </button>
                                          </>
                                        ) : (job.niche_preset === 'nobre_investidor' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#nobreinvestidor'))) ? (
                                          <>
                                            <button
                                              type="button"
                                              className="btn btn-primary btn-xs"
                                              onClick={() => copyToClipboard(formatNobreInvestidorCaption(fullComplianceText, 'instagram'), `${job.job_id}-ig`)}
                                              title="Copiar legenda com #nobreinvestidor #mercadofinanceiro @umnobreinvestidor"
                                            >
                                              {copiedId === `${job.job_id}-ig` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-ig` ? 'IG Copiado!' : 'Copiar IG (@umnobreinvestidor)'}
                                            </button>
                                            <button
                                              type="button"
                                              className="btn btn-outline btn-xs"
                                              onClick={() => copyToClipboard(formatNobreInvestidorCaption(fullComplianceText, 'youtube'), `${job.job_id}-yt`)}
                                              title="Copiar legenda com #nobreinvestidor #mercadofinanceiro @nobreinvestidor"
                                            >
                                              {copiedId === `${job.job_id}-yt` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-yt` ? 'YT Copiado!' : 'Copiar YT (@nobreinvestidor)'}
                                            </button>
                                          </>
                                        ) : (job.niche_preset === 'befitway' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#befitway'))) ? (
                                          <>
                                            <button
                                              type="button"
                                              className="btn btn-primary btn-xs"
                                              onClick={() => copyToClipboard(formatBeFitWayCaption(fullComplianceText, 'instagram'), `${job.job_id}-bfw-ig`)}
                                              title="Copiar legenda com #befitway #theclippers @befitway"
                                            >
                                              {copiedId === `${job.job_id}-bfw-ig` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-bfw-ig` ? 'IG/TK Copiado!' : 'Copiar IG/TK (@befitway)'}
                                            </button>
                                            <button
                                              type="button"
                                              className="btn btn-outline btn-xs"
                                              onClick={() => copyToClipboard(formatBeFitWayCaption(fullComplianceText, 'youtube'), `${job.job_id}-bfw-yt`)}
                                              title="Copiar legenda com #befitway #theclippers @BeFitWay"
                                            >
                                              {copiedId === `${job.job_id}-bfw-yt` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-bfw-yt` ? 'YT Copiado!' : 'Copiar YT (@BeFitWay)'}
                                            </button>
                                          </>
                                        ) : (job.niche_preset === 'rafa_junior' || (job.generated_caption && job.generated_caption.toLowerCase().includes('#asuavezpassou'))) ? (
                                          <>
                                            <button
                                              type="button"
                                              className="btn btn-primary btn-xs"
                                              onClick={() => copyToClipboard(formatRafaJuniorCaption(fullComplianceText, 'instagram'), `${job.job_id}-rj-ig`)}
                                              title="Copiar legenda com #rafaejunior #asuavezpassou #theclippers @rafaejunioroficial"
                                            >
                                              {copiedId === `${job.job_id}-rj-ig` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-rj-ig` ? 'IG/TK Copiado!' : 'Copiar IG/TK (@rafaejunioroficial)'}
                                            </button>
                                            <button
                                              type="button"
                                              className="btn btn-outline btn-xs"
                                              onClick={() => copyToClipboard(formatRafaJuniorCaption(fullComplianceText, 'youtube'), `${job.job_id}-rj-yt`)}
                                              title="Copiar legenda com #rafaejunior #asuavezpassou #theclippers @RafaeJunior"
                                            >
                                              {copiedId === `${job.job_id}-rj-yt` ? <Check size={12} /> : <Copy size={12} />}
                                              {copiedId === `${job.job_id}-rj-yt` ? 'YT Copiado!' : 'Copiar YT (@RafaeJunior)'}
                                            </button>
                                          </>
                                        ) : (
                                          <button
                                            type="button"
                                            className="btn btn-primary btn-xs"
                                            onClick={() => copyToClipboard(fullComplianceText, job.job_id)}
                                          >
                                            {copiedId === job.job_id ? <Check size={12} /> : <Copy size={12} />}
                                            {copiedId === job.job_id ? 'Copiado!' : (outputs.length > 1 ? `Copiar Legenda Parte ${activeClipIndex + 1}` : 'Copiar Legenda')}
                                          </button>
                                        )}
                                      </>
                                    ) : (
                                      <>
                                        <button
                                          type="button"
                                          className="btn btn-primary btn-xs"
                                          onClick={() => handleSaveCaption(job, activeClipIndex, outputs.length)}
                                          disabled={isSavingCaption}
                                          style={{ background: '#10b981', borderColor: '#10b981' }}
                                        >
                                          <Save size={11} /> {isSavingCaption ? 'Salvando...' : 'Salvar'}
                                        </button>
                                        <button
                                          type="button"
                                          className="btn btn-outline btn-xs"
                                          onClick={handleCancelEditCaption}
                                          disabled={isSavingCaption}
                                        >
                                          <X size={11} /> Cancelar
                                        </button>
                                      </>
                                    )}
                                  </div>
                                </div>

                                {isEditing ? (
                                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                    <textarea
                                      className="input"
                                      rows={6}
                                      style={{
                                        width: '100%',
                                        fontSize: '.82rem',
                                        lineHeight: 1.4,
                                        fontFamily: 'inherit',
                                        padding: '8px 10px',
                                        resize: 'vertical',
                                      }}
                                      value={editCaptionDraft}
                                      onChange={e => setEditCaptionDraft(e.target.value)}
                                      placeholder="Edite a legenda aqui..."
                                    />
                                    <span style={{ fontSize: '.72rem', color: 'var(--text-muted)' }}>
                                      💡 Dica: Pode adicionar hashtags contextuais (ex: #gta #games). As hashtags e marcações obrigatórias da campanha serão preservadas automaticamente (limite máximo de 5).
                                    </span>
                                  </div>
                                ) : (
                                  <div className="copy-box" style={{ whiteSpace: 'pre-wrap', maxHeight: 220, overflowY: 'auto' }}>
                                    {fullComplianceText}
                                  </div>
                                )}
                              </div>
                            )
                          })()}
                        </div>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>
      </div>

      {/* ── Modal de Canais Autorizados (Whitelist) ─────────────── */}
      {showChannelsModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Canais autorizados"
          onClick={() => setShowChannelsModal(false)}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.75)',
            backdropFilter: 'blur(4px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
            padding: 16,
          }}
        >
          <div className="card" onClick={e => e.stopPropagation()} style={{
            width: '100%',
            maxWidth: 680,
            maxHeight: '90vh',
            display: 'flex',
            flexDirection: 'column',
            padding: 0,
            overflow: 'hidden',
            border: '1px solid rgba(56, 189, 248, 0.3)',
            boxShadow: '0 20px 50px rgba(0,0,0,0.5)',
          }}>
            {/* Header Modal */}
            <div style={{
              padding: '16px 20px',
              borderBottom: '1px solid var(--border)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              background: 'var(--surface-2)',
            }}>
              <div>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 800, display: 'flex', alignItems: 'center', gap: 8, margin: 0 }}>
                  <ShieldCheck size={18} color="#38bdf8" /> Whitelist de Canais Autorizados
                </h3>
                <p style={{ fontSize: '.75rem', color: 'var(--text-dim)', margin: '4px 0 0 0' }}>
                  Apenas canais ativos nesta lista passam pelo Pre-flight Check para evitar strikes e processos.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-outline btn-xs"
                style={{ padding: 6 }}
                onClick={() => setShowChannelsModal(false)}
              >
                <X size={16} />
              </button>
            </div>

            {/* Conteúdo com Scroll */}
            <div style={{ padding: 20, overflowY: 'auto', flex: 1 }}>
              {/* Seção Pilar 3: Descoberta de Vídeos Creative Commons */}
              <div style={{
                padding: 14,
                background: 'rgba(34, 197, 94, 0.05)',
                borderRadius: 10,
                border: '1px solid rgba(34, 197, 94, 0.25)',
                marginBottom: 16,
              }}>
                <div style={{ fontSize: '.84rem', fontWeight: 700, marginBottom: 6, display: 'flex', alignItems: 'center', gap: 6, color: '#4ade80' }}>
                  <Sparkles size={14} color="#4ade80" /> Descobrir Vídeos Creative Commons (Zero Risco)
                </div>
                <p style={{ fontSize: '.72rem', color: 'var(--text-dim)', marginBottom: 10 }}>
                  Busque palestras, aulas e ciências no YouTube sob licença aberta CC. O VideoFlow preenche a URL e aplica o preset educativo com 1 clique.
                </p>
                <form onSubmit={handleSearchCreativeCommons} style={{ display: 'flex', gap: 8, marginBottom: ccSearchResults.length ? 10 : 0 }}>
                  <input
                    type="text"
                    className="input"
                    placeholder="Ex: astrofísica, inteligência artificial, história, tedx"
                    value={ccSearchQuery}
                    onChange={e => setCcSearchQuery(e.target.value)}
                    style={{ fontSize: '.82rem', padding: '6px 10px', flex: 1 }}
                  />
                  <button
                    type="submit"
                    className="btn btn-sm btn-outline"
                    disabled={ccSearching || !ccSearchQuery.trim()}
                    style={{ gap: 6, borderColor: 'rgba(34, 197, 94, 0.4)', color: '#4ade80' }}
                  >
                    {ccSearching ? <RefreshCw size={13} style={{ animation: 'spin 1.2s linear infinite' }} /> : <Sparkles size={13} />}
                    {ccSearching ? 'Buscando CC…' : 'Buscar Vídeos CC'}
                  </button>
                </form>

                {ccSearchResults.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                    {ccSearchResults.map(v => (
                      <div
                        key={v.id}
                        style={{
                          padding: '8px 10px',
                          background: 'var(--surface-1)',
                          border: '1px solid var(--border)',
                          borderRadius: 6,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 10,
                        }}
                      >
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div style={{ fontSize: '.78rem', fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {v.title}
                          </div>
                          <div style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                            Autor: {v.uploader} • <span style={{ color: '#4ade80' }}>Licença Aberta CC</span>
                          </div>
                        </div>
                        <button
                          type="button"
                          className="btn btn-xs btn-primary"
                          onClick={() => handleSelectCCVideo(v)}
                          style={{ fontSize: '.7rem', padding: '3px 8px', whiteSpace: 'nowrap' }}
                        >
                          Usar Vídeo 🎬
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Formulário de Cadastro Rápido de Canal */}
              <form onSubmit={handleAddChannel} style={{
                padding: 14,
                background: 'var(--surface-2)',
                borderRadius: 10,
                border: '1px solid var(--border)',
                marginBottom: 20,
              }}>
                <div style={{ fontSize: '.84rem', fontWeight: 700, marginBottom: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Plus size={14} color="#38bdf8" /> Adicionar Canal à Whitelist
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10, marginBottom: 10 }}>
                  <div>
                    <label className="label" style={{ fontSize: '.74rem', marginBottom: 4 }}>URL ou @handle do Canal *</label>
                    <input
                      type="text"
                      className="input"
                      placeholder="Ex: @flowpdc ou link do YouTube"
                      value={newChanUrl}
                      onChange={e => setNewChanUrl(e.target.value)}
                      style={{ fontSize: '.82rem', padding: '7px 10px' }}
                    />
                  </div>
                  <div>
                    <label className="label" style={{ fontSize: '.74rem', marginBottom: 4 }}>Nome Amigável</label>
                    <input
                      type="text"
                      className="input"
                      placeholder="Ex: Flow Podcast"
                      value={newChanName}
                      onChange={e => setNewChanName(e.target.value)}
                      style={{ fontSize: '.82rem', padding: '7px 10px' }}
                    />
                  </div>
                  <div>
                    <label className="label" style={{ fontSize: '.74rem', marginBottom: 4 }}>Categoria do Canal</label>
                    <select
                      className="input"
                      value={newChanCategory}
                      onChange={e => {
                        const cat = e.target.value
                        setNewChanCategory(cat)
                        if (cat === 'podcast_oficial') {
                          setNewChanDelay(24)
                          setNewChanPreset('podcast_mesa')
                          setNewChanLicense('standard_with_rules')
                        } else if (cat === 'campanha_clipador') {
                          setNewChanDelay(24)
                          setNewChanPreset('clipador')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_autoclipper') {
                          setNewChanDelay(0)
                          setNewChanPreset('toguro_slimex')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_achismos') {
                          setNewChanDelay(0)
                          setNewChanPreset('achismos_tv')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_nobre_investidor') {
                          setNewChanDelay(0)
                          setNewChanPreset('nobre_investidor')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_befitway') {
                          setNewChanDelay(0)
                          setNewChanPreset('befitway')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_sicoob') {
                          setNewChanDelay(0)
                          setNewChanPreset('sicoob')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_podpah_realoficial') {
                          setNewChanDelay(0)
                          setNewChanPreset('podpah_realoficial')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_jon_vlogs') {
                          setNewChanDelay(0)
                          setNewChanPreset('jon_vlogs')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_robozinho19') {
                          setNewChanDelay(0)
                          setNewChanPreset('robozinho19')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_kiko_chicabana') {
                          setNewChanDelay(0)
                          setNewChanPreset('kiko_chicabana')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'campanha_perfeitos_mentirosos') {
                          setNewChanDelay(0)
                          setNewChanPreset('perfeitos_mentirosos')
                          setNewChanLicense('clipper_campaign')
                        } else if (cat === 'livre_cc') {
                          setNewChanDelay(0)
                          setNewChanPreset('educativo_cc')
                          setNewChanLicense('creative_commons')
                        }
                      }}
                      style={{ fontSize: '.82rem', padding: '7px 10px' }}
                    >
                      <option value="podcast_oficial">🎙️ Podcast Oficial (Carência 24h)</option>
                      <option value="campanha_clipador">🚀 Campanha para Clipadores</option>
                      <option value="campanha_autoclipper">💪 Campanha AutoClipper (Toguro & Slimex)</option>
                      <option value="campanha_achismos">🎙️ Campanha AchismosTV (Podcast & Gerações)</option>
                      <option value="campanha_nobre_investidor">📈 Campanha Nobre Investidor (AutoClipper)</option>
                      <option value="campanha_befitway">🥗 Campanha BeFitWay (AutoClipper)</option>
                      <option value="campanha_sicoob">💚 Campanha Sicoob (AutoClipper)</option>
                      <option value="campanha_podpah_realoficial">🎙️ Campanha Podpah 4.0 (Real Oficial)</option>
                      <option value="campanha_jon_vlogs">🎬 Campanha Jon Vlogs (Cut.Pro)</option>
                      <option value="campanha_robozinho19">🎮 Campanha Robozinho19 (Cut.Pro)</option>
                      <option value="campanha_kiko_chicabana">🎶 Campanha Kiko Chicabana Exclusive (Cut.Pro)</option>
                      <option value="campanha_perfeitos_mentirosos">🎬 Campanha Perfeitos Mentirosos (Prime Video)</option>
                      <option value="livre_cc">🌍 Livre / Creative Commons (Zero Risco)</option>
                    </select>
                  </div>
                  <div style={{ maxWidth: 140 }}>
                    <label className="label" style={{ fontSize: '.74rem', marginBottom: 4 }}>Carência (Horas)</label>
                    <input
                      type="number"
                      className="input"
                      min="0"
                      max="168"
                      value={newChanDelay}
                      onChange={e => setNewChanDelay(e.target.value)}
                      style={{ fontSize: '.82rem', padding: '7px 10px' }}
                    />
                  </div>
                  <div>
                    <label className="label" style={{ fontSize: '.74rem', marginBottom: 4 }}>Link da Regra / Prova de Autorização</label>
                    <input
                      type="text"
                      className="input"
                      placeholder="Ex: link do post, regulamento ou bio autorizando"
                      value={newChanProof}
                      onChange={e => setNewChanProof(e.target.value)}
                      style={{ fontSize: '.82rem', padding: '7px 10px' }}
                    />
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 10 }}>
                  <button
                    type="submit"
                    className="btn btn-sm btn-primary"
                    disabled={addingChannel}
                    style={{ gap: 6 }}
                  >
                    {addingChannel ? <RefreshCw size={14} style={{ animation: 'spin 1.2s linear infinite' }} /> : <Plus size={14} />}
                    {addingChannel ? 'Verificando…' : 'Adicionar à Whitelist'}
                  </button>
                </div>
              </form>

              {/* Lista de Canais */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                  <span style={{ fontSize: '.8rem', fontWeight: 700, color: 'var(--text-main)' }}>
                    Canais Homologados ({authorizedChannels.length})
                  </span>
                  <button
                    type="button"
                    className="btn btn-outline btn-xs"
                    onClick={handleCheckChannelsNow}
                    disabled={checkingChannels}
                    style={{ gap: 6, color: '#38bdf8', borderColor: 'rgba(56,189,248,0.3)' }}
                  >
                    <RefreshCw size={12} style={{ animation: checkingChannels ? 'spin 1.2s linear infinite' : 'none' }} />
                    {checkingChannels ? 'Buscando novos episódios…' : 'Buscar Novos Episódios 🤖'}
                  </button>
                </div>

                {channelsLoading ? (
                  <div style={{ textAlign: 'center', padding: 20, color: 'var(--text-dim)', fontSize: '.85rem' }}>
                    Carregando canais autorizados…
                  </div>
                ) : authorizedChannels.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: 24, color: 'var(--text-dim)', fontSize: '.85rem' }}>
                    Nenhum canal homologado ainda.
                  </div>
                ) : (
                  authorizedChannels.map(ch => (
                    <div
                      key={ch.id}
                      style={{
                        padding: '12px 14px',
                        background: 'var(--surface-1)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 12,
                        opacity: ch.is_active ? 1 : 0.6,
                      }}
                    >
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span style={{ fontWeight: 700, fontSize: '.9rem', color: 'var(--text-main)' }}>
                            {ch.name}
                          </span>
                          {ch.handle && (
                            <span style={{ fontSize: '.75rem', color: '#38bdf8', fontFamily: 'var(--font-mono)' }}>
                              {ch.handle}
                            </span>
                          )}
                          <span className={`badge ${ch.is_active ? 'badge-success' : 'badge-muted'}`} style={{ fontSize: '.68rem', padding: '2px 6px' }}>
                            {ch.is_active ? 'Ativo' : 'Inativo'}
                          </span>
                          <span className="badge badge-muted" style={{ fontSize: '.68rem', padding: '2px 6px' }}>
                            ⏳ {ch.min_delay_hours}h carência
                          </span>
                          {ch.auto_watch && (
                            <span className="badge badge-info" style={{ fontSize: '.65rem', padding: '1px 5px' }}>
                              🤖 Auto
                            </span>
                          )}
                        </div>
                        {ch.policy_notes && (
                          <div style={{ fontSize: '.72rem', color: 'var(--text-dim)', marginTop: 3 }}>
                            {ch.policy_notes}
                          </div>
                        )}
                        {ch.last_checked_at && (
                          <div style={{ fontSize: '.68rem', color: 'var(--text-dim)', marginTop: 2 }}>
                            Última verificação: {new Date(ch.last_checked_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}
                          </div>
                        )}
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <button
                          type="button"
                          className={`btn btn-xs ${ch.auto_watch ? 'btn-primary' : 'btn-outline'}`}
                          onClick={() => handleToggleAutoWatch(ch)}
                          style={{ fontSize: '.72rem', padding: '3px 8px' }}
                          title="Monitorar novos episódios deste canal automaticamente"
                        >
                          {ch.auto_watch ? '🤖 Watcher Ativo' : 'Watcher Off'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-outline btn-xs"
                          onClick={() => handleToggleChannel(ch)}
                          style={{ fontSize: '.72rem', padding: '3px 8px' }}
                        >
                          {ch.is_active ? 'Pausar' : 'Ativar'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-outline btn-xs"
                          onClick={() => handleDeleteChannel(ch.id)}
                          style={{ color: '#f87171', borderColor: 'rgba(239,68,68,0.3)', padding: '3px 6px' }}
                          title="Remover da Whitelist"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal de Gestão de Takedowns / DMCA (Sprint 3) ──────── */}
      {showCutproModal && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Cut.Pro API"
          style={{
            position: 'fixed', inset: 0, zIndex: 9999,
            background: 'rgba(0,0,0,0.72)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16
          }}
          onClick={() => setShowCutproModal(false)}
        >
          <div
            className="card"
            style={{ width: '100%', maxWidth: 680, maxHeight: '85vh', overflowY: 'auto', padding: 24 }}
            onClick={e => e.stopPropagation()}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.08rem', display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Zap size={18} color="#34d399" /> Cut.Pro API — Leitura Gratuita (0 créditos)
                </h3>
                <p style={{ margin: '4px 0 0', fontSize: '.76rem', color: 'var(--text-dim)' }}>
                  Saldo, extrato de campeonatos, contas vinculadas, templates e pré-análise de links.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-outline btn-xs"
                  onClick={fetchCutproOverview}
                  disabled={loadingCutpro}
                >
                  {loadingCutpro ? 'Atualizando…' : '🔄 Atualizar'}
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-xs"
                  onClick={() => setShowCutproModal(false)}
                >
                  Fechar
                </button>
              </div>
            </div>

            {!cutproOverview?.configured ? (
              <div style={{ padding: 14, borderRadius: 8, background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.3)', fontSize: '.82rem', color: '#fde68a' }}>
                <code>CUTPRO_API_KEY</code> não configurada no backend (<code>.env</code>). Adicione a chave para habilitar a leitura automática.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                {/* Resumo Workspace & Saldo */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 10 }}>
                  <div style={{ padding: 12, borderRadius: 8, background: 'var(--surface-2)', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '.7rem', color: 'var(--text-dim)' }}>Workspace</div>
                    <div style={{ fontWeight: 700, fontSize: '.86rem', marginTop: 2 }}>{cutproOverview.workspace?.name || '—'}</div>
                    <div style={{ fontSize: '.72rem', color: 'var(--text-muted)', marginTop: 2 }}>Plano: {cutproOverview.workspace?.plan_name || '—'}</div>
                  </div>
                  <div style={{ padding: 12, borderRadius: 8, background: 'rgba(16,185,129,0.08)', border: '1px solid rgba(16,185,129,0.3)' }}>
                    <div style={{ fontSize: '.7rem', color: '#6ee7b7' }}>Créditos Disponíveis</div>
                    <div style={{ fontWeight: 800, fontSize: '1.2rem', color: '#34d399', marginTop: 2 }}>
                      {cutproOverview.balance?.unlimited ? 'Ilimitado' : (cutproOverview.balance?.credits ?? 0)}
                    </div>
                    <div style={{ fontSize: '.7rem', color: 'var(--text-dim)' }}>Templates salvos: {cutproOverview.templates_total ?? 0}</div>
                  </div>
                </div>

                {/* Contas Conectadas */}
                <div style={{ padding: 12, borderRadius: 8, background: 'var(--surface-2)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '.78rem', fontWeight: 700, marginBottom: 8 }}>
                    Contas Vinculadas no Cut.Pro ({(cutproOverview.connections || []).length})
                  </div>
                  {(cutproOverview.connections || []).length === 0 ? (
                    <div style={{ fontSize: '.76rem', color: 'var(--text-dim)' }}>Nenhuma conta social vinculada ainda.</div>
                  ) : (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                      {cutproOverview.connections.map(c => (
                        <span key={c.id} className="badge badge-info" style={{ fontSize: '.74rem', padding: '4px 10px' }}>
                          {String(c.platform || '').toUpperCase()} • @{c.username}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {/* Extrato / Campeonatos */}
                <div style={{ padding: 12, borderRadius: 8, background: 'var(--surface-2)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '.78rem', fontWeight: 700, marginBottom: 8 }}>
                    Extrato Recente ({(cutproOverview.transactions || []).length})
                    {(cutproOverview.championship_transactions || []).length > 0 && (
                      <span className="badge badge-success" style={{ marginLeft: 8, fontSize: '.66rem' }}>
                        {cutproOverview.championship_transactions.length} de campeonatos
                      </span>
                    )}
                  </div>
                  {(cutproOverview.transactions || []).length === 0 ? (
                    <div style={{ fontSize: '.76rem', color: 'var(--text-dim)' }}>Sem movimentações recentes.</div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 160, overflowY: 'auto' }}>
                      {cutproOverview.transactions.slice(0, 10).map(tx => (
                        <div key={tx.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '.75rem', padding: '6px 8px', borderRadius: 6, background: 'var(--surface-3)' }}>
                          <div>
                            <div style={{ fontWeight: 600 }}>{tx.description || tx.type}</div>
                            <div style={{ fontSize: '.68rem', color: 'var(--text-dim)' }}>
                              {tx.reference_type} • {tx.created_at ? new Date(tx.created_at).toLocaleString('pt-BR') : ''}
                            </div>
                          </div>
                          <div style={{ fontWeight: 700, color: Number(tx.amount) >= 0 ? '#34d399' : '#f87171' }}>
                            {Number(tx.amount) >= 0 ? `+${tx.amount}` : tx.amount} cr
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Pré-análise gratuita de vídeo */}
                <form onSubmit={handleAnalyzeCutproVideo} style={{ padding: 12, borderRadius: 8, background: 'var(--surface-2)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '.78rem', fontWeight: 700, marginBottom: 6 }}>
                    Pré-análise Gratuita de Link (<code>POST /videos/info</code>)
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input
                      type="url"
                      className="input"
                      placeholder={url || 'https://www.youtube.com/watch?v=... ou https://kick.com/...'}
                      value={cutproInfoUrl}
                      onChange={e => setCutproInfoUrl(e.target.value)}
                      style={{ flex: 1, fontSize: '.8rem', padding: '6px 10px' }}
                    />
                    <button type="submit" className="btn btn-primary btn-xs" disabled={loadingCutproInfo}>
                      {loadingCutproInfo ? 'Analisando…' : 'Consultar (0 cr)'}
                    </button>
                  </div>
                  {cutproInfoResult && (
                    <pre style={{ marginTop: 8, padding: 8, borderRadius: 6, background: '#0f172a', color: '#cbd5e1', fontSize: '.7rem', maxHeight: 150, overflow: 'auto' }}>
                      {JSON.stringify(cutproInfoResult, null, 2)}
                    </pre>
                  )}
                </form>
              </div>
            )}
          </div>
        </div>
      )}

      {showTakedownsModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Gestão de Takedowns e DMCA"
          onClick={() => setShowTakedownsModal(false)}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.75)',
            backdropFilter: 'blur(4px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
            padding: 16,
          }}
        >
          <div className="card" onClick={e => e.stopPropagation()} style={{
            width: '100%',
            maxWidth: 720,
            maxHeight: '90vh',
            display: 'flex',
            flexDirection: 'column',
            padding: 0,
            overflow: 'hidden',
            border: '1px solid rgba(239, 68, 68, 0.35)',
            boxShadow: '0 20px 50px rgba(0,0,0,0.5)',
          }}>
            {/* Header Modal */}
            <div style={{
              padding: '16px 20px',
              borderBottom: '1px solid var(--border)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              background: 'var(--surface-2)',
            }}>
              <div>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 800, display: 'flex', alignItems: 'center', gap: 8, margin: 0, color: '#f87171' }}>
                  <Shield size={18} color="#f87171" /> Central de Takedowns & Conformidade
                </h3>
                <p style={{ fontSize: '.75rem', color: 'var(--text-dim)', margin: '4px 0 0 0' }}>
                  Solicitações de retirada enviadas por detentores de direitos. A aprovação remove o post imediatamente via Kill Switch.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-outline btn-xs"
                style={{ padding: 6 }}
                onClick={() => setShowTakedownsModal(false)}
              >
                <X size={16} />
              </button>
            </div>

            {/* Conteúdo com Scroll */}
            <div style={{ padding: 20, overflowY: 'auto', flex: 1 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <div style={{ fontSize: '.84rem', fontWeight: 700 }}>
                  Solicitações Recebidas ({takedowns.length})
                </div>
                <button
                  type="button"
                  className="btn btn-outline btn-xs"
                  onClick={fetchTakedowns}
                  disabled={takedownsLoading}
                >
                  <RefreshCw size={12} style={{ animation: takedownsLoading ? 'spin 1.2s linear infinite' : 'none' }} /> Atualizar
                </button>
              </div>

              {takedowns.length === 0 ? (
                <div style={{ textAlign: 'center', padding: 30, color: 'var(--text-dim)', background: 'var(--surface-2)', borderRadius: 10 }}>
                  Nenhuma notificação de takedown pendente. O pipeline está em conformidade com as regras de Fair Use!
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {takedowns.map(t => (
                    <div
                      key={t.id}
                      style={{
                        padding: '12px 14px',
                        background: 'var(--surface-2)',
                        borderRadius: 10,
                        border: '1px solid var(--border)',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 8,
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 8 }}>
                        <div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span style={{ fontWeight: 700, fontSize: '.88rem' }}>{t.claimant_name}</span>
                            <span style={{ fontSize: '.74rem', color: 'var(--text-dim)' }}>({t.claimant_email})</span>
                            <span className={`badge ${t.status === 'resolved' ? 'badge-success' : t.status === 'rejected' ? 'badge-muted' : 'badge-danger'}`} style={{ fontSize: '.64rem' }}>
                              {t.status === 'resolved' ? 'Resolvido (Excluído)' : t.status === 'rejected' ? 'Rejeitado' : 'Pendente ⚠️'}
                            </span>
                          </div>
                          {t.video_url && (
                            <div style={{ fontSize: '.72rem', color: 'var(--primary-lit)', marginTop: 2 }}>
                              Vídeo: {t.video_url}
                            </div>
                          )}
                        </div>
                        <div style={{ fontSize: '.7rem', color: 'var(--text-dim)' }}>
                          {t.created_at ? new Date(t.created_at).toLocaleString('pt-BR') : ''}
                        </div>
                      </div>

                      <div style={{ fontSize: '.76rem', color: 'var(--text-muted)', background: 'var(--surface-3)', padding: '6px 10px', borderRadius: 6 }}>
                        <strong>Justificativa:</strong> {t.reason}
                      </div>

                      {t.status === 'pending' && (
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
                          <button
                            type="button"
                            className="btn btn-xs"
                            style={{ background: '#ef4444', color: '#fff' }}
                            onClick={() => handleResolveTakedown(t.id)}
                          >
                            🛑 Aceitar & Excluir (Kill Switch)
                          </button>
                          <button
                            type="button"
                            className="btn btn-outline btn-xs"
                            onClick={() => handleRejectTakedown(t.id)}
                          >
                            Rejeitar (Fair Use)
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <button
        type="button"
        className="btn btn-primary btn-sm mobile-preview-fab"
        aria-label="Ver Preview 9:16"
        onClick={() => document.getElementById('phone-preview')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
      >
        <Smartphone size={15} /> Preview 9:16
      </button>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
      `}</style>
    </div>
  )
}
