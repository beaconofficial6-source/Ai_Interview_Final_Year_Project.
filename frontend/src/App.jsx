import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Award,
  BookOpen,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Eye,
  EyeOff,
  FileText,
  Globe,
  GraduationCap,
  History,
  Image as ImageIcon,
  Layers,
  Loader2,
  Moon,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Trash2,
  UploadCloud,
  Wand2,
  X,
  XCircle,
} from "lucide-react";
import {
  deleteGenerationById,
  fetchGenerationById,
  fetchHealth,
  fetchHistory,
  generateQuestions,
} from "./api";

const DEFAULT_MAX_FILE_SIZE_MB = 5;
const DOCUMENT_EXTENSIONS = [".pdf", ".txt", ".md", ".csv"];
const IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp"];
const ALL_ALLOWED_EXTENSIONS = [...DOCUMENT_EXTENSIONS, ...IMAGE_EXTENSIONS];
const QUESTION_PRESETS = [5, 10, 15, 20, 30];

const DIFFICULTIES = [
  { value: "EASY", label: "Easy", tone: "emerald" },
  { value: "MEDIUM", label: "Medium", tone: "amber" },
  { value: "HARD", label: "Hard", tone: "rose" },
  { value: "MIXED", label: "Mixed", tone: "violet" },
];

const FORMATS = [
  { value: "MIXED", label: "Mixed" },
  { value: "MCQ", label: "MCQ" },
  { value: "SHORT_ANSWER", label: "Short Answer" },
  { value: "TRUE_FALSE", label: "True / False" },
];

const PROMPT_CHIPS = [
  "Include key dates & findings from paper",
  "GATE / Competitive exam level",
  "Interview-style conceptual questions",
  "Include numerical & edge-case scenarios",
];

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getExtension(filename) {
  const idx = filename.lastIndexOf(".");
  return idx >= 0 ? filename.slice(idx).toLowerCase() : "";
}

function formatRelativeTime(iso) {
  if (!iso) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}

function InputTypeIcon({ type, size = 15 }) {
  if (type === "FILE" || type === "COMBINED") return <FileText size={size} />;
  if (type === "IMAGE") return <ImageIcon size={size} />;
  return <BookOpen size={size} />;
}

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem("aqg_theme") || "light");
  const [topic, setTopic] = useState("");
  const [questionCount, setQuestionCount] = useState(5);
  const [difficulty, setDifficulty] = useState("MEDIUM");
  const [questionFormat, setQuestionFormat] = useState("MIXED");
  const [additionalComment, setAdditionalComment] = useState("");

  const [selectedFile, setSelectedFile] = useState(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState(null);
  const [isDragging, setIsDragging] = useState(false);

  const [health, setHealth] = useState(null);
  const [maxFileSizeMb, setMaxFileSizeMb] = useState(DEFAULT_MAX_FILE_SIZE_MB);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  // Study modes: "review" or "quiz"
  const [studyMode, setStudyMode] = useState("review");
  const [showAllAnswers, setShowAllAnswers] = useState(false);
  const [revealedIds, setRevealedIds] = useState({});
  const [quizSelections, setQuizSelections] = useState({});
  const [copied, setCopied] = useState(false);

  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  const fileInputRef = useRef(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("aqg_theme", theme);
  }, [theme]);

  useEffect(() => {
    loadHealthAndHistory();
  }, []);

  useEffect(() => {
    return () => {
      if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    };
  }, [imagePreviewUrl]);

  async function loadHealthAndHistory() {
    try {
      const h = await fetchHealth();
      setHealth(h);
      if (h?.maxFileSizeMb) setMaxFileSizeMb(h.maxFileSizeMb);
    } catch {
      setHealth(null);
    }

    setHistoryLoading(true);
    try {
      const items = await fetchHistory();
      setHistory(Array.isArray(items) ? items : []);
    } catch {
      setHistory([]);
    } finally {
      setHistoryLoading(false);
    }
  }

  function clearSelectedFile() {
    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    setSelectedFile(null);
    setImagePreviewUrl(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function validateAndSetFile(file) {
    if (!file) return;
    setError("");

    const ext = getExtension(file.name);
    if (!ALL_ALLOWED_EXTENSIONS.includes(ext)) {
      setError(
        `Unsupported file format "${ext || "unknown"}". Allowed: PDF, TXT, MD, CSV, PNG, JPG, JPEG, WEBP.`
      );
      clearSelectedFile();
      return;
    }

    const maxBytes = maxFileSizeMb * 1024 * 1024;
    if (file.size > maxBytes) {
      setError(
        `File "${file.name}" (${formatBytes(file.size)}) exceeds the ${maxFileSizeMb} MB upload limit.`
      );
      clearSelectedFile();
      return;
    }

    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    setSelectedFile(file);
    if (IMAGE_EXTENSIONS.includes(ext)) {
      setImagePreviewUrl(URL.createObjectURL(file));
    } else {
      setImagePreviewUrl(null);
    }
  }

  function appendPromptChip(text) {
    setAdditionalComment((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return text;
      if (trimmed.toLowerCase().includes(text.toLowerCase())) return prev;
      return `${trimmed}. ${text}`;
    });
  }

  function resetForm() {
    setTopic("");
    setAdditionalComment("");
    setQuestionCount(5);
    setDifficulty("MEDIUM");
    setQuestionFormat("MIXED");
    setError("");
    clearSelectedFile();
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    const count = Number(questionCount);
    if (!Number.isInteger(count) || count < 1 || count > 50) {
      setError("Please choose between 1 and 50 questions.");
      return;
    }

    if (!topic.trim() && !selectedFile) {
      setError("Please enter a Topic / Title or upload a file (PDF, doc, or photo).");
      return;
    }

    setLoading(true);
    try {
      const data = await generateQuestions({
        topic,
        questionCount: count,
        difficulty,
        questionFormat,
        additionalComment,
        file: selectedFile,
      });
      setResult(data);
      setRevealedIds({});
      setQuizSelections({});
      setShowAllAnswers(false);
      await loadHealthAndHistory();
    } catch (err) {
      setError(err.message || "Failed to generate questions.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectHistory(id) {
    setError("");
    try {
      const data = await fetchGenerationById(id);
      setResult(data);
      setRevealedIds({});
      setQuizSelections({});
      setShowAllAnswers(false);
    } catch (err) {
      setError(err.message || "Could not load saved generation.");
    }
  }

  async function handleDeleteHistory(e, id) {
    e.stopPropagation();
    try {
      await deleteGenerationById(id);
      setHistory((prev) => prev.filter((item) => item.id !== id));
      if (result?.id === id) setResult(null);
    } catch (err) {
      setError(err.message || "Could not delete history entry.");
    }
  }

  function toggleSingleAnswer(num) {
    setRevealedIds((prev) => ({
      ...prev,
      [num]: !(showAllAnswers ? prev[num] !== false : prev[num]),
    }));
  }

  function isAnswerVisible(num) {
    if (studyMode === "quiz") {
      return Boolean(quizSelections[num]) || Boolean(revealedIds[num]);
    }
    if (showAllAnswers) return revealedIds[num] !== false;
    return Boolean(revealedIds[num]);
  }

  function handleToggleAllAnswers() {
    const next = !showAllAnswers;
    setShowAllAnswers(next);
    setRevealedIds({});
  }

  function handleQuizPick(questionNumber, option) {
    if (quizSelections[questionNumber]) return;
    setQuizSelections((prev) => ({ ...prev, [questionNumber]: option }));
  }

  function handleCopyAll() {
    if (!result?.questions?.length) return;
    const text = [
      `Topic: ${result.topic}`,
      result.summary ? `Summary: ${result.summary}` : "",
      "",
      ...result.questions.map((q) => {
        const opts =
          q.options && q.options.length
            ? q.options.map((opt, idx) => `   ${String.fromCharCode(65 + idx)}. ${opt}`).join("\n")
            : "";
        return [
          `Q${q.questionNumber}. ${q.questionText}`,
          opts,
          `Answer: ${q.correctAnswer}`,
          q.explanation ? `Explanation: ${q.explanation}` : "",
          "",
        ]
          .filter(Boolean)
          .join("\n");
      }),
    ]
      .filter((line) => line !== undefined)
      .join("\n");

    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function handleDownloadJson() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `questions-${result.topic.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const fileUsagePercent = selectedFile
    ? Math.min(100, Math.round((selectedFile.size / (maxFileSizeMb * 1024 * 1024)) * 100))
    : 0;

  const interactiveQuestions = (result?.questions || []).filter(
    (q) => q.options && q.options.length > 0
  );
  const quizAnsweredCount = interactiveQuestions.filter(
    (q) => quizSelections[q.questionNumber]
  ).length;
  const quizCorrectCount = interactiveQuestions.filter(
    (q) =>
      quizSelections[q.questionNumber] &&
      quizSelections[q.questionNumber].trim().toLowerCase() ===
        q.correctAnswer.trim().toLowerCase()
  ).length;

  return (
    <div className="app-shell">
      <div className="ambient-glow" aria-hidden="true" />

      {/* Sticky Glass Topbar */}
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-icon">
              <Sparkles size={20} />
            </div>
            <div>
              <div className="brand-title-row">
                <h1>AI Question Generator</h1>
                <span className="studio-tag">Studio</span>
              </div>
              <p>
                Transform topics, research papers, or files into structured assessments with Ollama (
                {health?.aiModel || "qwen2.5:7b"})
              </p>
            </div>
          </div>

          <div className="topbar-actions">
            <div className="status-pills">
              <span className="pill pill-neutral">Max {maxFileSizeMb} MB</span>
              <span className={`pill ${health?.status === "UP" ? "pill-ok" : "pill-warn"}`}>
                <span className="status-dot" />
                {health?.status === "UP" ? "Backend Ready" : "Backend Offline"}
              </span>
              <span
                className={`pill ${health?.aiModelReady ? "pill-ok" : "pill-warn"}`}
                title={
                  health?.aiModelReady
                    ? `Ollama model ${health?.aiModel || "qwen2.5:7b"} is ready`
                    : `Ensure FastAPI ai-service and Ollama (${health?.aiModel || "qwen2.5:7b"}) are running`
                }
              >
                <span className="status-dot" />
                {health?.aiModelReady
                  ? `Ollama: ${health?.aiModel || "qwen2.5:7b"}`
                  : "Ollama Offline"}
              </span>
              <span
                className={`pill ${health?.tavilyConfigured ? "pill-ok" : "pill-warn"}`}
                title={
                  health?.tavilyConfigured
                    ? "Tavily MCP web search is enabled for current topics"
                    : "Add TAVILY_API_KEY in .env to enable live web search for current topics"
                }
              >
                <span className="status-dot" />
                {health?.tavilyConfigured ? "Web RAG: Tavily Ready" : "Web RAG: Key Not Set"}
              </span>
            </div>

            <button
              type="button"
              className="theme-btn"
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
              title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              aria-label="Toggle color theme"
            >
              {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
            </button>
          </div>
        </div>
      </header>

      <main className="main-grid">
        {/* Left Studio Rail: 2 Input Sections (Text + File) */}
        <aside className="left-column">
          <form className="card form-card" onSubmit={handleSubmit}>
            <div className="card-header">
              <div className="header-title-group">
                <SlidersHorizontal size={17} className="accent-icon" />
                <h2>Source &amp; Settings</h2>
              </div>
              <button
                type="button"
                className="ghost-link-btn"
                onClick={resetForm}
                title="Reset form inputs"
              >
                <RotateCcw size={13} />
                <span>Reset</span>
              </button>
            </div>

            {/* Section 1: Text (Topic / Title) */}
            <div className="field">
              <div className="label-row">
                <label htmlFor="topic-input">Topic / Title</label>
                <span className="optional-tag">
                  {selectedFile ? "Optional focus title" : "Required if no file"}
                </span>
              </div>
              <input
                id="topic-input"
                type="text"
                placeholder="e.g., Attention Is All You Need, Operating Systems, Climate Report"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
              />
            </div>

            {/* Section 2: File (PDF / Document / Photo merged) */}
            <div className="field">
              <div className="label-row">
                <label>
                  <FileText size={14} className="accent-icon" />
                  <span>Upload File (PDF, Document, or Image)</span>
                </label>
                <span className="limit-tag">Max {maxFileSizeMb} MB</span>
              </div>

              {!selectedFile ? (
                <div
                  className={`dropzone ${isDragging ? "dragging" : ""}`}
                  onClick={() => fileInputRef.current?.click()}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setIsDragging(true);
                  }}
                  onDragLeave={() => setIsDragging(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setIsDragging(false);
                    validateAndSetFile(e.dataTransfer.files?.[0]);
                  }}
                >
                  <div className="dropzone-badge">
                    <UploadCloud size={22} />
                  </div>
                  <p className="dropzone-title">
                    Drop your PDF, doc, or image here or <span>browse</span>
                  </p>
                  <div className="ext-pills">
                    {ALL_ALLOWED_EXTENSIONS.map((ext) => (
                      <span key={ext}>{ext.replace(".", "").toUpperCase()}</span>
                    ))}
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="hidden-input"
                    accept=".pdf,.txt,.md,.csv,.png,.jpg,.jpeg,.webp"
                    onChange={(e) => validateAndSetFile(e.target.files?.[0])}
                  />
                </div>
              ) : (
                <div className="file-preview-card">
                  <div className="file-preview-row">
                    {imagePreviewUrl ? (
                      <img
                        src={imagePreviewUrl}
                        alt="Uploaded preview"
                        className="image-thumb"
                      />
                    ) : (
                      <div className="file-icon-box">
                        <FileText size={20} />
                      </div>
                    )}
                    <div className="file-meta">
                      <div className="file-name">{selectedFile.name}</div>
                      <div className="file-size">
                        {formatBytes(selectedFile.size)} of {maxFileSizeMb} MB limit
                      </div>
                    </div>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={clearSelectedFile}
                      title="Remove file"
                    >
                      <X size={16} />
                    </button>
                  </div>
                  <div className="size-bar-track">
                    <div
                      className="size-bar-fill"
                      style={{ width: `${fileUsagePercent}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Question Count Slider + Presets */}
            <div className="field">
              <div className="label-row">
                <label htmlFor="count-input">Number of Questions</label>
                <div className="count-badge-wrap">
                  <input
                    id="count-input"
                    type="number"
                    min={1}
                    max={50}
                    className="count-inline-input"
                    value={questionCount}
                    onChange={(e) => setQuestionCount(e.target.value)}
                  />
                  <span>Qs</span>
                </div>
              </div>

              <input
                type="range"
                min={1}
                max={50}
                value={Math.min(50, Math.max(1, Number(questionCount) || 1))}
                onChange={(e) => setQuestionCount(Number(e.target.value))}
                className="range-slider"
                aria-label="Question count slider"
              />

              <div className="preset-row">
                {QUESTION_PRESETS.map((n) => (
                  <button
                    key={n}
                    type="button"
                    className={`preset-btn ${Number(questionCount) === n ? "active" : ""}`}
                    onClick={() => setQuestionCount(n)}
                  >
                    {n}
                  </button>
                ))}
              </div>
            </div>

            {/* Difficulty Pills */}
            <div className="field">
              <label>Difficulty Level</label>
              <div className="chip-grid-4">
                {DIFFICULTIES.map((d) => (
                  <button
                    key={d.value}
                    type="button"
                    className={`choice-pill ${difficulty === d.value ? "active" : ""}`}
                    onClick={() => setDifficulty(d.value)}
                  >
                    <span className={`tone-dot tone-${d.tone}`} />
                    <span>{d.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Question Format Pills */}
            <div className="field">
              <label>Question Format</label>
              <div className="chip-grid-2">
                {FORMATS.map((f) => (
                  <button
                    key={f.value}
                    type="button"
                    className={`choice-pill ${questionFormat === f.value ? "active" : ""}`}
                    onClick={() => setQuestionFormat(f.value)}
                  >
                    <span>{f.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Additional Comment + Quick Chips */}
            <div className="field">
              <label htmlFor="comment-input">Additional Instructions (Optional)</label>
              <textarea
                id="comment-input"
                rows={3}
                placeholder="Describe target audience, exam style, or ask about specific dates/data..."
                value={additionalComment}
                onChange={(e) => setAdditionalComment(e.target.value)}
              />
              <div className="suggestion-chips">
                {PROMPT_CHIPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    className="suggestion-chip"
                    onClick={() => appendPromptChip(chip)}
                  >
                    + {chip}
                  </button>
                ))}
              </div>
            </div>

            {error && (
              <div className="alert alert-error" role="alert">
                <AlertCircle size={17} />
                <span>{error}</span>
              </div>
            )}

            <button type="submit" className="primary-btn" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 size={18} className="spin" />
                  <span>Generating {questionCount} Questions...</span>
                </>
              ) : (
                <>
                  <Wand2 size={18} />
                  <span>Generate {questionCount} Questions</span>
                </>
              )}
            </button>
          </form>

          {/* Saved History Card */}
          <div className="card history-card">
            <div className="card-header">
              <div className="header-title-group">
                <History size={16} className="accent-icon" />
                <h2>Recent Generations</h2>
              </div>
              <span className="muted-count">{history.length} saved</span>
            </div>

            {historyLoading ? (
              <p className="empty-muted">Loading saved sets...</p>
            ) : history.length === 0 ? (
              <p className="empty-muted">
                Your generated sets are automatically saved to MySQL and will appear here.
              </p>
            ) : (
              <ul className="history-list">
                {history.map((item) => (
                  <li
                    key={item.id}
                    className={`history-item ${result?.id === item.id ? "active" : ""}`}
                    onClick={() => handleSelectHistory(item.id)}
                  >
                    <div className="history-icon">
                      <InputTypeIcon type={item.inputType} size={15} />
                    </div>
                    <div className="history-main">
                      <div className="history-topic">{item.topic}</div>
                      <div className="history-meta">
                        <span>{item.questionCount} Qs</span>
                        <span>•</span>
                        <span>{item.difficulty}</span>
                        <span>•</span>
                        <span>{formatRelativeTime(item.createdAt)}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="icon-btn danger"
                      title="Delete generation"
                      onClick={(e) => handleDeleteHistory(e, item.id)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>

        {/* Right Workspace */}
        <section className="right-column">
          {!result && !loading && (
            <div className="card hero-empty">
              <div className="hero-orb">
                <GraduationCap size={34} />
              </div>
              <h2>Ready to Build Your Assessment</h2>
              <p>
                Enter a topic or paper title, attach a PDF/document or image file, and generate
                tailored questions you can review or test yourself on in Practice Quiz mode.
              </p>

              <div className="capability-grid two-cards">
                <div className="cap-card">
                  <BookOpen size={18} />
                  <strong>Topic &amp; Title</strong>
                  <span>Generate exam or interview sets from any subject or paper title</span>
                </div>
                <div className="cap-card">
                  <FileText size={18} />
                  <strong>PDF, Docs &amp; Images</strong>
                  <span>Extracts full text, dates, and metadata cleanly (max {maxFileSizeMb} MB)</span>
                </div>
              </div>
            </div>
          )}

          {loading && (
            <div className="results-stack" aria-busy="true">
              <div className="card loading-banner">
                <Loader2 size={22} className="spin accent-icon" />
                <div>
                  <strong>Crafting {questionCount} {difficulty.toLowerCase()} questions...</strong>
                  <p>
                    Analyzing your source material with Ollama ({health?.aiModel || "qwen2.5:7b"}).
                  </p>
                </div>
              </div>
              {[1, 2, 3].map((idx) => (
                <div key={idx} className="card skeleton-card">
                  <div className="skeleton-line short" />
                  <div className="skeleton-line long" />
                  <div className="skeleton-line med" />
                  <div className="skeleton-grid">
                    <div className="skeleton-box" />
                    <div className="skeleton-box" />
                  </div>
                </div>
              ))}
            </div>
          )}

          {result && !loading && (
            <div className="results-stack">
              {/* Summary & Toolbar Card */}
              <div className="card result-header-card">
                <div className="result-top">
                  <div className="result-title-block">
                    <div className="result-badges">
                      <span className="badge badge-primary">
                        <InputTypeIcon type={result.inputType} size={12} />
                        {result.inputType}
                      </span>
                      <span className="badge">{result.difficulty}</span>
                      <span className="badge">{result.questionFormat}</span>
                      <span className="badge">{result.questions.length} Questions</span>
                      {result.sourceFilename && (
                        <span className="badge">{result.sourceFilename}</span>
                      )}
                    </div>
                    <h2>{result.topic}</h2>
                    {result.summary && <p className="summary-text">{result.summary}</p>}
                    {result.ragUsed && result.sources && result.sources.length > 0 && (
                      <div className="rag-sources-bar">
                        <span className="rag-label">
                          <Globe size={13} />
                          <span>Grounded Sources (RAG):</span>
                        </span>
                        <div className="rag-source-links">
                          {result.sources.map((src, idx) =>
                            src.url ? (
                              <a
                                key={idx}
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                className="rag-source-chip"
                              >
                                {src.title || src.url}
                              </a>
                            ) : (
                              <span key={idx} className="rag-source-chip">
                                {src.title}
                              </span>
                            )
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Mode Switcher: Review vs Interactive Quiz */}
                  <div className="mode-switch" role="group" aria-label="Study mode">
                    <button
                      type="button"
                      className={`mode-btn ${studyMode === "review" ? "active" : ""}`}
                      onClick={() => setStudyMode("review")}
                    >
                      <Layers size={14} />
                      <span>Review</span>
                    </button>
                    <button
                      type="button"
                      className={`mode-btn ${studyMode === "quiz" ? "active" : ""}`}
                      onClick={() => setStudyMode("quiz")}
                    >
                      <Award size={14} />
                      <span>Practice Quiz</span>
                    </button>
                  </div>
                </div>

                {/* Toolbar */}
                <div className="toolbar-row">
                  <div className="action-bar">
                    {studyMode === "review" ? (
                      <button
                        type="button"
                        className="secondary-btn"
                        onClick={handleToggleAllAnswers}
                      >
                        {showAllAnswers ? <EyeOff size={14} /> : <Eye size={14} />}
                        <span>{showAllAnswers ? "Hide All Answers" : "Reveal All Answers"}</span>
                      </button>
                    ) : (
                      <div className="quiz-score-pill">
                        <Award size={15} />
                        <span>
                          Score: <strong>{quizCorrectCount}</strong> / {interactiveQuestions.length || result.questions.length}
                          {quizAnsweredCount > 0 ? ` (${quizAnsweredCount} answered)` : ""}
                        </span>
                        {quizAnsweredCount > 0 && (
                          <button
                            type="button"
                            className="reset-quiz-btn"
                            onClick={() => setQuizSelections({})}
                          >
                            Reset
                          </button>
                        )}
                      </div>
                    )}

                    <button type="button" className="secondary-btn" onClick={handleCopyAll}>
                      {copied ? <Check size={14} /> : <Copy size={14} />}
                      <span>{copied ? "Copied!" : "Copy Text"}</span>
                    </button>

                    <button type="button" className="secondary-btn" onClick={handleDownloadJson}>
                      <Download size={14} />
                      <span>Export JSON</span>
                    </button>
                  </div>
                </div>
              </div>

              {/* Question Cards */}
              {result.questions.map((q) => {
                const visible = isAnswerVisible(q.questionNumber);
                const picked = quizSelections[q.questionNumber];

                return (
                  <article key={q.questionNumber} className="card question-card">
                    <div className="question-top">
                      <span className="q-num">Question {q.questionNumber}</span>
                      <span className="q-type">{q.questionType.replace("_", " ")}</span>
                    </div>

                    <h3 className="q-text">{q.questionText}</h3>

                    {q.options && q.options.length > 0 && (
                      <ul className="options-list">
                        {q.options.map((opt, idx) => {
                          const isCorrectOption =
                            opt.trim().toLowerCase() === q.correctAnswer.trim().toLowerCase();
                          const isPicked = picked === opt;

                          let stateClass = "";
                          if (studyMode === "quiz" && picked) {
                            if (isCorrectOption) stateClass = "correct";
                            else if (isPicked) stateClass = "wrong";
                          } else if (studyMode === "review" && visible && isCorrectOption) {
                            stateClass = "correct";
                          }

                          const Tag = studyMode === "quiz" ? "button" : "div";

                          return (
                            <li key={idx}>
                              <Tag
                                type={studyMode === "quiz" ? "button" : undefined}
                                className={`option-item ${
                                  studyMode === "quiz" ? "interactive" : ""
                                } ${stateClass}`}
                                onClick={
                                  studyMode === "quiz"
                                    ? () => handleQuizPick(q.questionNumber, opt)
                                    : undefined
                                }
                              >
                                <span className="option-letter">
                                  {String.fromCharCode(65 + idx)}
                                </span>
                                <span className="option-text">{opt}</span>
                                {stateClass === "correct" && (
                                  <CheckCircle2 size={17} className="status-icon-ok" />
                                )}
                                {stateClass === "wrong" && (
                                  <XCircle size={17} className="status-icon-bad" />
                                )}
                              </Tag>
                            </li>
                          );
                        })}
                      </ul>
                    )}

                    <div className="answer-section">
                      {(studyMode === "review" || !q.options?.length) && (
                        <button
                          type="button"
                          className="answer-toggle-btn"
                          onClick={() => toggleSingleAnswer(q.questionNumber)}
                        >
                          {visible ? <EyeOff size={14} /> : <Eye size={14} />}
                          <span>
                            {visible ? "Hide Answer" : "Show Answer & Explanation"}
                          </span>
                        </button>
                      )}

                      {visible && (
                        <div className="answer-box">
                          <div className="answer-line">
                            <strong>Correct Answer:</strong> {q.correctAnswer}
                          </div>
                          {q.explanation && (
                            <div className="explanation">
                              <strong>Explanation:</strong> {q.explanation}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
