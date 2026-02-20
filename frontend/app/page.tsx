'use client';

import React, { useState, useEffect } from 'react';
import ModelViewer from '../components/ModelViewer';
import ChatPanel from '../components/ChatPanel';
import { Circle, Wifi, WifiOff } from 'lucide-react';
import clsx from 'clsx';

export default function Home() {
  const [stlUrl, setStlUrl] = useState<string | null>(null);
  const [meta, setMeta] = useState<any>(null);
  const [backendConnected, setBackendConnected] = useState<boolean | null>(null);

  useEffect(() => {
    // Check backend health
    const checkHealth = async () => {
      try {
        const url = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:8000';
        const res = await fetch(`${url}/api/health`);
        if (res.ok) {
          const data = await res.json();
          setBackendConnected(data.status === 'ok');
        } else {
          setBackendConnected(false);
        }
      } catch (e) {
        setBackendConnected(false);
      }
    };
    checkHealth();
  }, []);

  const handleModelReady = (newStlUrl: string, stepUrl: string, newMeta?: any) => {
    setStlUrl(newStlUrl);
    setMeta(newMeta);
  };

  return (
    <main className="flex h-screen w-screen overflow-hidden bg-slate-950 text-white">
      {/* Left: 3D Viewer (70%) */}
      <div className="w-[70%] h-full relative border-r border-slate-800">
        <div className="absolute top-4 left-4 z-10 flex flex-col gap-2">
          <div className="bg-slate-900/80 backdrop-blur px-4 py-2 rounded border border-slate-700 flex items-center gap-3">
            <h1 className="font-bold text-lg tracking-tight">Prompt2CAD</h1>
            <div className={clsx("flex items-center gap-1.5 text-xs px-2 py-0.5 rounded-full border",
              backendConnected === true ? "bg-green-500/10 border-green-500/20 text-green-400" :
                backendConnected === false ? "bg-red-500/10 border-red-500/20 text-red-400" :
                  "bg-slate-500/10 border-slate-500/20 text-slate-400"
            )}>
              {backendConnected === true ? <Wifi className="w-3 h-3" /> :
                backendConnected === false ? <WifiOff className="w-3 h-3" /> :
                  <Circle className="w-3 h-3 animate-pulse" />}
              <span>{backendConnected === true ? "Backend Connected" :
                backendConnected === false ? "Backend Disconnected" : "Connecting..."}</span>
            </div>
          </div>
        </div>
        <ModelViewer stlUrl={stlUrl} meta={meta} />
      </div>

      {/* Right: Chat (30%) */}
      <div className="w-[30%] h-full">
        <ChatPanel onModelReady={handleModelReady} />
      </div>
    </main>
  );
}
