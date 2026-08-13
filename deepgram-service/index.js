require('dotenv').config();
const { DeepgramClient } = require('@deepgram/sdk');
const http = require('http');

const STREAM_URL =
  'https://playerservices.streamtheworld.com/api/livestream-redirect/CSPANRADIOAAC.aac';

// Tracks whether a transcription session is currently running, so
// /start-transcription actually reflects reality instead of being a no-op.
let activeSocket = null;
let starting = false;

const live = async () => {
  const apiKey = process.env.DEEPGRAM_API_KEY;
  if (!apiKey) {
    throw new Error('Set DEEPGRAM_API_KEY in .env');
  }

  const deepgram = new DeepgramClient({ apiKey });

  const socket = await deepgram.listen.v1.connect({
    model: 'nova-3',
    language: 'en',
    smart_format: 'true',
    interim_results: 'true',
  });
  activeSocket = socket;

  socket.on('message', (data) => {
    if (data.type === 'Results' && data.channel?.alternatives?.[0]) {
      const transcript = data.channel.alternatives[0].transcript;
      if (transcript) {
        const isFinal = data.is_final;
        console.log(isFinal ? `[final] ${transcript}` : `[partial] ${transcript}`);
      }
    }
  });

  socket.on('close', () => {
    console.log('Connection closed.');
    activeSocket = null;
  });

  socket.on('error', (err) => {
    console.error(err);
    activeSocket = null;
  });

  socket.connect();
  await socket.waitForOpen();

  console.log(`Transcribing ${STREAM_URL}...\n`);

  const response = await fetch(STREAM_URL, { redirect: 'follow' });
  if (!response.ok || !response.body) {
    throw new Error(`Stream fetch failed: ${response.status}`);
  }

  const reader = response.body.getReader();

  const pump = async () => {
    if (!activeSocket) return; // stopped/errored out mid-stream
    const { done, value } = await reader.read();
    if (done) return;
    activeSocket.sendMedia(value);
    return pump();
  };

  await pump();
};

// HTTP server for health checks and start commands
const server = http.createServer((req, res) => {
  if (req.url === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok', service: 'deepgram', transcribing: !!activeSocket }));
  } else if (req.url === '/start-transcription' && req.method === 'POST') {
    if (activeSocket || starting) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ status: 'already running' }));
      return;
    }
    starting = true;
    live()
      .catch((err) => console.error('Transcription failed:', err))
      .finally(() => { starting = false; });
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'transcription started' }));
  } else {
    res.writeHead(404);
    res.end();
  }
});

server.listen(3001, () => {
  console.log('Deepgram HTTP service running on port 3001');
  console.log('POST /start-transcription to begin, GET /health to check status.');
});

// NOTE: transcription no longer starts automatically on boot - previously
// live() ran unconditionally here, which meant the /start-transcription
// endpoint didn't actually start anything (it was always already running).
// Now it only starts when that endpoint is called.
