export type Route = 'pending' | 'opus' | 'sonnet' | 'off'

declare module 'claude-code' {
  interface PluginState {
    relay: { route: Shaped<Route> }
  }
}
