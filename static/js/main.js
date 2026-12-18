// Runs last. Deletes this page's files from the server when the page is closed or refreshed.
addEventListener("pagehide", () => {
  if (currentId) navigator.sendBeacon(`/api/songs/${currentId}/remove`);
  if (ytId) navigator.sendBeacon(`/api/songs/${ytId}/remove`);
  if (dkId) navigator.sendBeacon(`/api/songs/${dkId}/remove`);
});
