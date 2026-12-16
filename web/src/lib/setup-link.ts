/** The setup code the server put after `#code=` in the link it printed (`hash` is the address's fragment). */
export function codeFromHash(hash: string): string {
  const match = /(?:^#?|&)code=([^&]*)/.exec(hash);
  if (match?.[1] === undefined) return "";
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return "";
  }
}
