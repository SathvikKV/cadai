'use client';

import React, { Suspense, useEffect } from 'react';
import { Canvas, useLoader } from '@react-three/fiber';
import { OrbitControls, Stage, Grid } from '@react-three/drei';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader';
import clsx from 'clsx';

interface ModelViewerProps {
    stlUrl: string | null;
    meta?: any;
}

function Model({ url }: { url: string }) {
    const geom = useLoader(STLLoader, url);
    return (
        <mesh geometry={geom} rotation={[-Math.PI / 2, 0, 0]} castShadow receiveShadow>
            <meshStandardMaterial color="#808080" roughness={0.5} metalness={0.5} />
        </mesh>
    );
}

export default function ModelViewer({ stlUrl, meta }: ModelViewerProps) {
    const fullUrl = stlUrl
        ? (stlUrl.startsWith("http") ? stlUrl : `${process.env.NEXT_PUBLIC_BACKEND_URL}${stlUrl}`) + `?t=${Date.now()}`
        : null;

    return (
        <div className="w-full h-full bg-slate-900 overflow-hidden relative">
            {!fullUrl && (
                <div className="absolute inset-0 flex items-center justify-center text-slate-500">
                    <p>No model loaded</p>
                </div>
            )}

            {meta && (
                <div className="absolute top-4 right-4 z-10 bg-slate-800/80 backdrop-blur p-3 rounded border border-slate-700 text-xs text-slate-300 pointer-events-none">
                    <h3 className="font-semibold text-slate-200 mb-1">Model Metadata</h3>
                    {meta.bbox && (
                        <div className="grid grid-cols-2 gap-x-4 gap-y-1">
                            <span>Dims:</span>
                            <span className="font-mono text-white">
                                {meta.bbox.map((v: number) => Math.round(v)).join(' x ')} mm
                            </span>
                        </div>
                    )}
                    {meta.feature_counts && (
                        <div className="mt-2 pt-2 border-t border-slate-700">
                            <div className="font-semibold mb-1">Features</div>
                            {Object.entries(meta.feature_counts).map(([k, v]) => (
                                <div key={k} className="flex justify-between">
                                    <span className="capitalize">{k.replace(/_/g, ' ')}:</span>
                                    <span className="font-mono text-white">{String(v)}</span>
                                </div>
                            ))}
                        </div>
                    )}
                    {meta.build_time_ms && (
                        <div className="mt-2 text-[10px] text-slate-500 text-right">
                            {meta.build_time_ms}ms build
                        </div>
                    )}
                </div>
            )}

            <Canvas shadows camera={{ position: [0, 0, 150], fov: 50 }}>
                <fog attach="fog" args={['#101010', 10, 500]} />
                <ambientLight intensity={0.5} />
                <directionalLight position={[10, 10, 10]} intensity={1} castShadow />

                <Suspense fallback={null}>
                    <Stage environment="city" intensity={0.5}>
                        {fullUrl && <Model url={fullUrl} />}
                    </Stage>
                </Suspense>

                <Grid infiniteGrid fadeDistance={400} fadeStrength={5} />
                <OrbitControls makeDefault />
            </Canvas>
        </div>
    );
}
