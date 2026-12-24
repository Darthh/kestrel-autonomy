// FearGreedFlow's password rules: 8 to 128 characters with a number and a symbol. The sign-up form
// shows them as a meter, and worker/accounts.ts refuses anything else.
export const PASSWORD_MAX = 128;

const number = (password: string) => /\d/.test(password);
const symbol = (password: string) => /[^\p{L}\p{N}\s]/u.test(password);

export function passwordError(password: unknown) {
  const ok = typeof password === "string" && password.length >= 8 && password.length <= PASSWORD_MAX && number(password) && symbol(password);
  return ok ? null : `Use a password of 8 to ${PASSWORD_MAX} characters with a number and a symbol.`;
}

/** One bar for each rule met, and a fourth, not required, for a long or mixed-case password. */
export function passwordStrength(password: string) {
  const long = password.length >= 8,
    strong = password.length >= 12 || (/\p{Ll}/u.test(password) && /\p{Lu}/u.test(password));
  const met = [long, number(password), symbol(password), strong].filter(Boolean).length;
  return {
    score: password ? Math.max(1, met) : 0,
    ok: passwordError(password) === null,
    label: !password ? "" : !long ? "Too short" : !number(password) ? "Add a number" : !symbol(password) ? "Add a symbol" : strong ? "Strong" : "Good",
  };
}
