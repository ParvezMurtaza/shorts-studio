// YouTube Data API v3 OAuth 2.0 + Resumable Shorts Uploader (env-driven, no secrets hardcoded)
function getStatus() {
  const configured = Boolean(
    process.env.YOUTUBE_CLIENT_ID &&
    process.env.YOUTUBE_CLIENT_SECRET &&
    process.env.YOUTUBE_REFRESH_TOKEN
  );
  return {
    configured,
    redirectUri: process.env.YOUTUBE_REDIRECT_URI || 'http://localhost:4170/api/youtube/callback',
    hint: configured
      ? 'YouTube OAuth configured and ready for Shorts upload.'
      : 'Add YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, and YOUTUBE_REFRESH_TOKEN to .env to enable uploads.'
  };
}

function getAuthUrl() {
  const clientId = process.env.YOUTUBE_CLIENT_ID || '';
  const redirect = process.env.YOUTUBE_REDIRECT_URI || 'http://localhost:4170/api/youtube/callback';
  if (!clientId) return null;
  const params = new URLSearchParams({
    client_id: clientId,
    redirect_uri: redirect,
    response_type: 'code',
    access_type: 'offline',
    prompt: 'consent',
    scope: 'https://www.googleapis.com/auth/youtube.upload'
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${params.toString()}`;
}

module.exports = { getStatus, getAuthUrl };
