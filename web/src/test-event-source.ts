/** Just enough of `EventSource` for the page: listeners by type, a ready state, and `close`. */
export class FakeEventSource {
  static instances: FakeEventSource[] = [];
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 2;
  readyState = 0;
  closed = false;
  private readonly listeners = new Map<string, (() => void)[]>();

  constructor(readonly url: string) {
    FakeEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: () => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.closed = true;
    this.readyState = 2;
  }

  emit(type: string): void {
    if (type === "ready") this.readyState = 1;
    for (const listener of this.listeners.get(type) ?? []) listener();
  }

  /** The connection broke. `final` is the browser giving up (readyState CLOSED) instead of retrying. */
  fail(final = false): void {
    this.readyState = final ? 2 : 0;
    this.emit("error");
  }
}

/** The latest stream a page opened. */
export function latestStream(): FakeEventSource {
  const stream = FakeEventSource.instances[FakeEventSource.instances.length - 1];
  if (stream === undefined) throw new Error("the page has not opened an event stream");
  return stream;
}
