import { useState, useEffect } from 'react';
import axios from 'axios';
import ReactMarkdown from 'react-markdown';
import { motion, AnimatePresence } from 'framer-motion';
import { Search, Loader2, FileText, CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001';

function App() {
    const [topic, setTopic] = useState('');
    const [isResearching, setIsResearching] = useState(false);
    const [reports, setReports] = useState([]);
    const [selectedReport, setSelectedReport] = useState(null);
    const [error, setError] = useState(null);
    const [reportsWarning, setReportsWarning] = useState(null);

    const runResearch = async (topic) => {
        const response = await fetch(`${API_BASE_URL}/research`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ topic }),
        });

        const data = await response.json();
        if (!response.ok) {
            throw new Error(data?.detail || 'Failed to start research');
        }

        return data;
    };

    // Poll for new reports occasionally or after starting research
    const fetchReports = async () => {
        try {
            const resp = await axios.get(`${API_BASE_URL}/reports`);
            if (resp.data.status === 'success') {
                const fetchedReports = resp.data.data || [];
                setReports(fetchedReports);
                setReportsWarning(resp.data.warning || null);
                if (fetchedReports.length > 0) {
                    setSelectedReport((prev) => {
                        if (!prev) return fetchedReports[0];
                        const stillExists = fetchedReports.find((report) => report.id === prev.id);
                        return stillExists || fetchedReports[0];
                    });
                }
            }
        } catch (err) {
            console.error("Failed to fetch reports:", err);
        }
    };

    useEffect(() => {
        fetchReports();
        const interval = setInterval(fetchReports, 10000); // Poll every 10s
        return () => clearInterval(interval);
    }, []);

    const handleResearch = async (e) => {
        e.preventDefault();
        if (!topic.trim()) return;

        const currentTopic = topic.trim();
        setIsResearching(true);
        setError(null);
        try {
            const result = await runResearch(currentTopic);
            setTopic('');
            if (result?.report) {
                setReports((prev) => {
                    const filtered = prev.filter((item) => item.id !== result.report.id);
                    return [result.report, ...filtered];
                });
                setSelectedReport(result.report);
            } else {
                await fetchReports();
            }
            setIsResearching(false);
        } catch (err) {
            setError(err?.message || err.response?.data?.detail || "An error occurred starting research.");
            setIsResearching(false);
        }
    };

    return (
        <div className="min-h-screen relative overflow-hidden font-sans selection:bg-indigo-500/30">
            {/* Dynamic Background */}
            <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-indigo-900/20 via-slate-950 to-slate-950"></div>
            <div className="absolute top-0 left-1/2 -z-10 -translate-x-1/2 w-[1000px] h-[500px] bg-indigo-500/20 blur-[120px] rounded-full mix-blend-screen opacity-50"></div>

            <header className="px-8 py-6 flex items-center justify-between border-b border-slate-800/60 glass-panel sticky top-0 z-50">
                <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
                        <Search className="w-5 h-5 text-white" />
                    </div>
                    <div>
                        <h1 className="text-xl font-bold text-slate-100 tracking-tight">Agentic Squad</h1>
                        <p className="text-xs text-slate-400 font-medium">Market Intelligence API</p>
                    </div>
                </div>
            </header>

            <main className="max-w-6xl mx-auto px-6 py-12 grid grid-cols-1 lg:grid-cols-12 gap-8">

                {/* Left Column: Input and History */}
                <div className="lg:col-span-4 space-y-6">
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="glass-panel p-6 rounded-2xl"
                    >
                        <h2 className="text-lg font-semibold mb-4 text-slate-200">Start New Research</h2>
                        <form onSubmit={handleResearch} className="space-y-4">
                            <div>
                                <input
                                    type="text"
                                    placeholder="e.g. AI Market Trends 2026..."
                                    value={topic}
                                    onChange={(e) => setTopic(e.target.value)}
                                    className="w-full bg-slate-950/50 border border-slate-700/50 rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/50 focus:border-indigo-500 transition-all placeholder:text-slate-500"
                                />
                            </div>

                            {error && (
                                <div className="flex items-center gap-2 text-red-400 text-sm bg-red-950/30 p-3 rounded-lg border border-red-900/50">
                                    <AlertCircle className="w-4 h-4 shrink-0" />
                                    <span>{error}</span>
                                </div>
                            )}

                            <button
                                type="submit"
                                disabled={isResearching}
                                className="w-full relative group overflow-hidden rounded-xl bg-indigo-600 px-4 py-3 font-medium text-white transition-all hover:bg-indigo-500 disabled:opacity-70 disabled:cursor-not-allowed"
                            >
                                <div className="absolute inset-0 w-full h-full bg-gradient-to-r from-transparent via-white/10 to-transparent -translate-x-full group-hover:animate-[shimmer_1.5s_infinite]"></div>
                                <div className="relative flex items-center justify-center gap-2">
                                    {isResearching ? (
                                        <>
                                            <Loader2 className="w-4 h-4 animate-spin" />
                                            <span>Agents Active...</span>
                                        </>
                                    ) : (
                                        <>
                                            <Search className="w-4 h-4" />
                                            <span>Deploy Agents</span>
                                        </>
                                    )}
                                </div>
                            </button>
                        </form>
                    </motion.div>

                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.1 }}
                        className="glass-panel rounded-2xl overflow-hidden flex flex-col max-h-[500px]"
                    >
                        <div className="px-6 py-4 border-b border-slate-800/60 flex items-center justify-between bg-slate-900/40">
                            <h3 className="font-semibold text-slate-200 flex items-center gap-2">
                                <FileText className="w-4 h-4 text-indigo-400" />
                                Recent Reports
                            </h3>
                            <button onClick={fetchReports} className="text-slate-400 hover:text-indigo-400 transition-colors">
                                <RefreshCw className="w-4 h-4" />
                            </button>
                        </div>

                        <div className="p-3 overflow-y-auto space-y-2 flex-1">
                            {reportsWarning && (
                                <p role="status" className="px-3 py-2 text-sm text-amber-300">{reportsWarning}</p>
                            )}
                            {reports.length === 0 ? (
                                <div className="text-center py-8 text-slate-500 text-sm">
                                    {reportsWarning ? 'No temporary reports yet.' : 'No reports generated yet.'}
                                </div>
                            ) : (
                                reports.map((report) => (
                                    <button
                                        key={report.id}
                                        onClick={() => setSelectedReport(report)}
                                        className={`w-full text-left p-4 rounded-xl transition-all ${selectedReport?.id === report.id ? 'bg-indigo-500/10 border-indigo-500/30' : 'hover:bg-slate-800/50 border-transparent'} border flex items-start gap-3`}
                                    >
                                        <CheckCircle2 className={`w-5 h-5 shrink-0 mt-0.5 ${selectedReport?.id === report.id ? 'text-indigo-400' : 'text-emerald-500/70'}`} />
                                        <div>
                                            <h4 className="font-medium text-slate-200 text-sm line-clamp-2">{report.topic}</h4>
                                            <span className="text-xs text-slate-500 mt-1 block">
                                                {new Date(report.created_at).toLocaleDateString()}
                                            </span>
                                        </div>
                                    </button>
                                ))
                            )}
                        </div>
                    </motion.div>
                </div>

                {/* Right Column: Report Viewer */}
                <div className="lg:col-span-8">
                    <AnimatePresence mode="wait">
                        {selectedReport ? (
                            <motion.div
                                key={selectedReport.id}
                                initial={{ opacity: 0, scale: 0.98 }}
                                animate={{ opacity: 1, scale: 1 }}
                                exit={{ opacity: 0, scale: 0.98 }}
                                className="glass-panel p-8 rounded-3xl min-h-[600px] relative"
                            >
                                <div className="absolute top-0 right-0 w-32 h-32 bg-indigo-500/10 blur-[50px] rounded-full mix-blend-screen pointer-events-none"></div>
                                <div className="mb-8 pb-6 border-b border-slate-800">
                                    <span className="text-indigo-400 text-sm font-bold tracking-wider uppercase mb-2 block">Research Report</span>
                                    <h2 className="text-3xl font-bold text-white leading-tight">{selectedReport.topic}</h2>
                                </div>

                                {selectedReport.storage_warning && (
                                    <p role="status" className="mb-6 text-sm text-amber-300">{selectedReport.storage_warning}</p>
                                )}

                                <div className="markdown-body text-slate-300">
                                    <ReactMarkdown>{selectedReport.report_content}</ReactMarkdown>
                                </div>
                            </motion.div>
                        ) : (
                            <motion.div
                                key="empty"
                                initial={{ opacity: 0 }}
                                animate={{ opacity: 1 }}
                                exit={{ opacity: 0 }}
                                className="glass-panel p-12 rounded-3xl min-h-[600px] flex flex-col items-center justify-center text-center border-dashed border-slate-700/50 bg-slate-900/30"
                            >
                                <div className="w-20 h-20 rounded-full bg-slate-800/50 flex items-center justify-center mb-6 ring-1 ring-slate-700/50">
                                    <FileText className="w-8 h-8 text-slate-500" />
                                </div>
                                <h3 className="text-xl font-medium text-slate-300 mb-2">No Report Selected</h3>
                                <p className="text-slate-500 max-w-sm">
                                    Select a generated report from the sidebar or start a new research process to see AI-generated insights here.
                                </p>
                            </motion.div>
                        )}
                    </AnimatePresence>
                </div>
            </main>
        </div>
    );
}

export default App;
