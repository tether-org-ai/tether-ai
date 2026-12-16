export interface Strength {
  /** 0 (nothing useful) to 4 (strong). */
  score: 0 | 1 | 2 | 3 | 4;
  label: string;
}

/**
 * An advisory meter for the setup screen. The server's rules decide (12 characters or more, not common, not simple,
 * not containing the username); this only tells the person early which way they are heading.
 */
export function passwordStrength(password: string, username = ""): Strength {
  if (password === "") return { score: 0, label: "Empty" };
  if (password.length < 12) return { score: 0, label: "Too short" };
  const name = username.trim().toLowerCase();
  if (name.length >= 3 && password.toLowerCase().includes(name)) return { score: 0, label: "Contains the username" };
  if (new Set(password).size < 6) return { score: 1, label: "Too simple" };
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(password)).length;
  const words = password.trim().split(/\s+/).length;
  if (password.length >= 20 || words >= 4) return { score: 4, label: "Strong" };
  if (password.length >= 16 || classes >= 3) return { score: 3, label: "Good" };
  return { score: 2, label: "Fair" };
}
