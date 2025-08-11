#!/usr/bin/env node

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

console.log('🔄 Restarting development server...');

// Kill any existing Next.js processes
const killProcess = spawn('taskkill', ['/f', '/im', 'node.exe'], { 
  stdio: 'inherit',
  shell: true 
});

killProcess.on('close', () => {
  console.log('✅ Killed existing processes');
  
  // Remove .next directory
  const nextDir = path.join(__dirname, '.next');
  if (fs.existsSync(nextDir)) {
    fs.rmSync(nextDir, { recursive: true, force: true });
    console.log('✅ Removed .next directory');
  }
  
  // Start dev server
  console.log('🚀 Starting development server...');
  const devProcess = spawn('npm', ['run', 'dev'], { 
    stdio: 'inherit',
    shell: true 
  });
  
  devProcess.on('error', (error) => {
    console.error('❌ Failed to start dev server:', error);
  });
});
