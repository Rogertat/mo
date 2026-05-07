/// <reference types="vite/client" />

declare module "*.svg" {
  const src: string
  export default src
}

declare module "*.png" {
  const src: string
  export default src
}

declare global {
    interface Window {
      __ENV__?: Record<string, string>;
    }
  }
  
  export {};