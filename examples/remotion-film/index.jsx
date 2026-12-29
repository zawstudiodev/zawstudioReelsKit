import React from 'react';
import { AbsoluteFill, Composition, interpolate, registerRoot, useCurrentFrame } from 'remotion';

function Title({ title }) {
  const frame = useCurrentFrame();
  const rise = interpolate(frame, [0, 20], [80, 0], { extrapolateRight: 'clamp' });
  return (
    <AbsoluteFill style={{ background: '#10202c', justifyContent: 'center', alignItems: 'center' }}>
      <h1 style={{ color: '#fff', font: '700 110px sans-serif', transform: `translateY(${rise}px)` }}>{title}</h1>
    </AbsoluteFill>
  );
}

function Root() {
  return (
    <Composition
      id="Title"
      component={Title}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={150}
      defaultProps={{ title: 'Your title' }}
    />
  );
}

registerRoot(Root);
