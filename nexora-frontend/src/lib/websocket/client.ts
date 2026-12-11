// ─────────────────────────────────────────────────────────────────────────────
// NEXORA WEBSOCKET CLIENT
// Resilient WebSocket manager with reconnect, backoff, and typed events
// ─────────────────────────────────────────────────────────────────────────────

export type WSStatus = "connecting" | "connected" | "disconnected" | "error";

export interface WSClientOptions {
  url: string;
  onMessage: (data: unknown) => void;
  onStatusChange: (status: WSStatus) => void;
  reconnectDelay?: number;
  maxReconnectDelay?: number;
  maxRetries?: number;
}

export class NexoraWSClient {
  private url: string;
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay: number;
  private maxReconnectDelay: number;
  private maxRetries: number;
  private retryCount = 0;
  private destroyed = false;

  private onMessage: (data: unknown) => void;
  private onStatusChange: (status: WSStatus) => void;

  constructor(options: WSClientOptions) {
    this.url = options.url;
    this.onMessage = options.onMessage;
    this.onStatusChange = options.onStatusChange;
    this.reconnectDelay = options.reconnectDelay ?? 1500;
    this.maxReconnectDelay = options.maxReconnectDelay ?? 30000;
    this.maxRetries = options.maxRetries ?? Infinity;
  }

  connect() {
    if (this.destroyed) return;

    this.onStatusChange("connecting");

    try {
      this.ws = new WebSocket(this.url);
    } catch {
      this._scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.retryCount = 0;
      this.onStatusChange("connected");
    };

    this.ws.onmessage = (ev: MessageEvent) => {
      try {
        const parsed = JSON.parse(ev.data as string);
        this.onMessage(parsed);
      } catch {
        // Silently drop malformed messages
      }
    };

    this.ws.onerror = () => {
      this.onStatusChange("error");
    };

    this.ws.onclose = () => {
      if (!this.destroyed) {
        this.onStatusChange("disconnected");
        this._scheduleReconnect();
      }
    };
  }

  private _scheduleReconnect() {
    if (this.destroyed) return;
    if (this.retryCount >= this.maxRetries) return;

    const delay = Math.min(
      this.reconnectDelay * Math.pow(1.5, this.retryCount),
      this.maxReconnectDelay
    );

    this.retryCount++;
    this.reconnectTimer = setTimeout(() => this.connect(), delay);
  }

  send(data: unknown) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    }
  }

  destroy() {
    this.destroyed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.ws?.close();
    this.ws = null;
  }
}
