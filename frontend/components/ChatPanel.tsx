'use client';

import React, { useState, useRef, useEffect } from 'react';
import { Send, Download, CircleDashed, Terminal, PlayCircle } from 'lucide-react';
import clsx from 'clsx';

interface ChatPanelProps {
    onModelReady: (stlUrl: string, stepUrl: string, meta?: any) => void;
}

interface Message {
    role: 'user' | 'assistant';
    content: string;
    type?: 'text' | 'progress' | 'error' | 'result';
    meta?: any;
}

const DEMO_PROMPTS = [
    "Piston diameter 60mm height 70mm",
    "Enclosure Case 110x55x25",
    "Plate 120x60x8 with 4 holes",
    "Sphere radius 50mm",
    "Pokéball (60mm) with groove and button"
];

export default function ChatPanel({ onModelReady }: ChatPanelProps) {
    const [prompt, setPrompt] = useState('');
    const [messages, setMessages] = useState<Message[]>([]);
    const [isGenerating, setIsGenerating] = useState(false);
    const [result, setResult] = useState<{ stl: string; step: string; meta?: any } | null>(null);
    const [lastPlan, setLastPlan] = useState<any>(null); // EDIT MODE STATE
    const chatBottomRef = useRef<HTMLDivElement>(null);
    const messagesEndRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    const consumeSSE = async (response: Response) => {
        if (!response.body) return;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n\n');
            buffer = lines.pop() || "";

            for (const line of lines) {
                if (line.startsWith('event: ')) {
                    const parts = line.split('\n');
                    const eventLine = parts[0];
                    const dataLine = parts[1];

                    if (eventLine && dataLine && dataLine.startsWith('data: ')) {
                        const event = eventLine.replace('event: ', '').trim();
                        const dataStr = dataLine.replace('data: ', '').trim();
                        try {
                            const data = JSON.parse(dataStr);

                            if (event === 'progress') {
                                setMessages(prev => {
                                    const last = prev[prev.length - 1];
                                    if (last.type === 'progress') {
                                        // Update existing progress message
                                        return prev.slice(0, -1).concat([{ ...last, content: data.message }]);
                                    }
                                    return [...prev, { role: 'assistant', content: data.message, type: 'progress' }];
                                });
                            } else if (event === 'plan') {
                                setLastPlan(data.plan);
                            } else if (event === 'patch') {
                                setMessages(prev => [...prev, { role: 'assistant', content: `Patching: ${data.reasoning}`, type: 'text' }]);
                            } else if (event === 'result') {
                                setResult({ stl: data.stl_url, step: data.step_url });
                                onModelReady(data.stl_url, data.step_url, data.meta);
                                setMessages(prev => [...prev, { role: 'assistant', content: "Model updated!", type: 'result' }]);
                                setIsGenerating(false);
                            } else if (event === 'error') {
                                setMessages(prev => [...prev, { role: 'assistant', content: `Error: ${data.message}`, type: 'error' }]);
                                setIsGenerating(false);
                            }
                        } catch (e) { console.error("SSE Parse", e); }
                    }
                }
            }
        }
    };

    const handleSend = async (text: string) => {
        if (!text.trim() || isGenerating) return;

        setPrompt('');
        setMessages(prev => [...prev, { role: 'user', content: text }]);
        setIsGenerating(true);
        setResult(null);

        try {
            if (lastPlan) {
                await handleCommandMessage(text, lastPlan);
            } else {
                await handleGenerateMessage(text);
            }
        } catch (error) {
            console.error("Error:", error);
            setMessages(prev => [...prev, { role: 'assistant', content: "Error: Failed to connect to backend.", type: 'error' }]);
            setIsGenerating(false);
        }
    };

    const handleGenerateMessage = async (text: string) => {
        const response = await fetch(`${process.env.NEXT_PUBLIC_BACKEND_URL}/api/generate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: text }),
        });
        await consumeSSE(response);
    };

    const handleCommandMessage = async (text: string, currentPlan: any) => {
        const response = await fetch(`${process.env.NEXT_PUBLIC_BACKEND_URL}/api/command`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command: text, current_plan: currentPlan, mode: "apply" }),
        });
        await consumeSSE(response);
    };

    const handleReset = () => {
        setLastPlan(null);
        setMessages(prev => [...prev, { role: 'assistant', content: "Session reset. Next prompt will generate a new model.", type: 'text' }]);
    };

    const onSubmit = (e?: React.FormEvent) => {
        e?.preventDefault();
        handleSend(prompt);
    };

    const runDemo = () => {
        const p = DEMO_PROMPTS[0];
        handleSend(p);
    };

    return (
        <div className="flex flex-col h-full bg-slate-950 text-slate-200 border-l border-slate-800">
            <div className="p-4 border-b border-slate-800 bg-slate-900 flex justify-between items-center">
                <div className="flex items-center gap-2">
                    <h2 className="font-semibold flex items-center gap-2">
                        Prompt2CAD AI
                        {isGenerating && <CircleDashed className="animate-spin w-4 h-4 text-blue-400" />}
                    </h2>
                    {lastPlan && (
                        <span className="px-2 py-0.5 text-xs bg-green-900 text-green-200 rounded animate-pulse border border-green-700">
                            Edit Mode
                        </span>
                    )}
                </div>
                <div className="flex gap-2">
                    {lastPlan && (
                        <button
                            onClick={handleReset}
                            className="px-2 py-1 text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 rounded border border-slate-700"
                        >
                            New Part
                        </button>
                    )}
                    <button onClick={runDemo} disabled={isGenerating} title="Run Demo" className="text-xs bg-slate-800 p-1.5 rounded hover:bg-slate-700 text-slate-400">
                        <PlayCircle className="w-4 h-4" />
                    </button>
                    {lastPlan && (
                        <button
                            onClick={() => handleSend("Add a cylinder boss at the base, diameter 30mm height 20mm")}
                            className="text-xs px-2 py-1 bg-purple-900/50 hover:bg-purple-800 rounded transition-colors text-purple-200 border border-purple-700 flex items-center gap-1"
                            title="Test Extrusion"
                        >
                            + Boss
                        </button>
                    )}
                </div>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.length === 0 && (
                    <div className="space-y-2">
                        <p className="text-sm text-slate-400 mb-4">Try a prompt:</p>
                        {DEMO_PROMPTS.map((p, i) => (
                            <button
                                key={i}
                                onClick={() => handleSend(p)}
                                className="block w-full text-left p-2 text-xs bg-slate-900 hover:bg-slate-800 rounded border border-slate-800 transition-colors"
                            >
                                {p}
                            </button>
                        ))}
                    </div>
                )}

                {messages.map((m, i) => (
                    <div
                        key={i}
                        className={clsx(
                            "p-3 rounded-lg text-sm max-w-[90%]",
                            m.role === 'user'
                                ? "bg-blue-600 ml-auto text-white"
                                : m.type === 'error' ? "bg-red-900/50 text-red-200 border border-red-800"
                                    : m.type === 'progress' ? "bg-transparent text-blue-400 font-mono text-xs pl-0"
                                        : "bg-slate-900 border border-slate-800 text-slate-300"
                        )}
                    >
                        {m.type === 'progress' && <Terminal className="w-3 h-3 inline mr-2 text-blue-500" />}
                        {m.content}
                    </div>
                ))}
                <div ref={chatBottomRef} />
            </div>

            {/* Bottom Controls: Steps & Plan */}
            {(lastPlan || (result && result.meta?.steps?.length > 0)) && (
                <div className="p-4 border-t border-slate-800 bg-slate-900/50">
                    {/* Steps Slider */}
                    {result && result.meta?.steps?.length > 0 && (
                        <div className="mb-4">
                            <label className="text-xs text-slate-400 block mb-1">Build Steps: {result.meta.steps.length}</label>
                            <input
                                type="range"
                                min={0}
                                max={result.meta.steps.length - 1}
                                defaultValue={result.meta.steps.length - 1}
                                className="w-full accent-blue-500 h-1 bg-slate-700 rounded-lg appearance-none cursor-pointer"
                                onChange={(e) => {
                                    const idx = parseInt(e.target.value);
                                    if (result.meta?.steps[idx]) {
                                        const step = result.meta.steps[idx];
                                        // Stl path is relative or basename?
                                        // Backend returns basename in steps, but full URL in main result.
                                        // We need to construct URL. stl_url in result is .../model.stl
                                        // step stl is .../step_XX.stl
                                        const baseUrl = result.stl.substring(0, result.stl.lastIndexOf('/') + 1);
                                        const stepUrl = baseUrl + step.stl;
                                        onModelReady(stepUrl, "");
                                    }
                                }}
                            />
                            <div className="flex justify-between text-[10px] text-slate-500 mt-1">
                                <span>Start</span>
                                <span>Final</span>
                            </div>
                        </div>
                    )}

                    {/* Collapsible Plan */}
                    <details className="group">
                        <summary className="text-xs text-slate-400 cursor-pointer flex items-center gap-1 list-none">
                            <span className="group-open:rotate-90 transition-transform">▸</span>
                            Active Plan ({lastPlan?.operations?.length || 0} ops)
                        </summary>
                        <div className="mt-2 text-[10px] font-mono bg-slate-950 p-2 rounded overflow-x-auto max-h-40 border border-slate-800">
                            {lastPlan ? (
                                <ul className="space-y-1">
                                    {lastPlan.operations.map((op: any, i: number) => (
                                        <li key={i} className="flex gap-2">
                                            <span className="text-slate-500">{i + 1}.</span>
                                            <span className="text-blue-400">{op.op}</span>
                                            <span className="text-slate-600 truncate">{op.name || op.target || ""}</span>
                                        </li>
                                    ))}
                                </ul>
                            ) : (
                                <pre>{JSON.stringify(lastPlan, null, 2)}</pre>
                            )}
                        </div>
                    </details>
                </div>
            )}

            {result && (
                <div className="p-4 bg-slate-900 border-t border-slate-800 grid grid-cols-2 gap-2">
                    {/* ... Downloads ... */}
                    <a href={result.stl} target="_blank" className="flex items-center justify-center gap-2 p-2 bg-slate-800 hover:bg-slate-700 rounded text-xs transition-colors"><Download className="w-4 h-4" /> STL</a>
                    <a href={result.step} target="_blank" className="flex items-center justify-center gap-2 p-2 bg-slate-800 hover:bg-slate-700 rounded text-xs transition-colors"><Download className="w-4 h-4" /> STEP</a>
                </div>
            )}

            <form onSubmit={onSubmit} className="p-4 border-t border-slate-800 bg-slate-900">
                {/* ... Input ... */}
                <div className="relative">
                    <input
                        type="text"
                        value={prompt}
                        onChange={(e) => setPrompt(e.target.value)}
                        disabled={isGenerating}
                        placeholder={lastPlan ? "Modify (e.g. 'add filleted slot')..." : "Describe your part..."}
                        className="w-full bg-slate-950 border border-slate-700 rounded-lg py-3 px-4 pr-12 text-sm focus:outline-none focus:border-blue-500 disabled:opacity-50"
                    />
                    <button type="submit" disabled={isGenerating || !prompt.trim()} className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 bg-blue-600 text-white rounded hover:bg-blue-500 disabled:opacity-50 disabled:bg-slate-700 transition-colors">
                        <Send className="w-4 h-4" />
                    </button>
                </div>
            </form>
        </div>
    );
}
