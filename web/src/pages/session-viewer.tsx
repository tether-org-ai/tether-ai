/** `/sessions/$key`: one session. The timeline arrives with task 7.2.2. */
export function SessionViewer({ sessionKey }: { sessionKey: string }) {
  return <h1 className="text-xl font-semibold">Session {sessionKey}</h1>;
}
