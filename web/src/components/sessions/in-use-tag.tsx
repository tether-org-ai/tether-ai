/** Says that an agent is writing to this session now: its file changed in the last 20 seconds. */
export function InUseTag() {
  return (
    <span
      title="Changed in the last 20 seconds"
      className="-my-px shrink-0 rounded-[10px] bg-success-bg px-2 py-0.5 text-[12px] leading-4 text-success-fg"
    >
      In use
    </span>
  );
}
