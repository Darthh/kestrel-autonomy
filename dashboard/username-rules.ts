// Usernames are public: they show over people's drones in KestrelBeam. The forms and worker/accounts.ts share these rules.
export const USERNAME_MAX = 20;

export function usernameError(name: unknown) {
  if (typeof name !== "string" || !/^[A-Za-z0-9_]{3,20}$/.test(name)) return `Use a username of 3 to ${USERNAME_MAX} letters, numbers or underscores.`;
  // "Guest 4821" is someone without an account, "Pilot 4821" an AI pilot, and nobody should pass for the site.
  if (/^(guest|admin|moderator|kestrel|pilot_*\d)/i.test(name)) return "That username is reserved. Pick another.";
  return null;
}
