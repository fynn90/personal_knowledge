/**
 * 测试环境补丁：为 jsdom 补充组件库依赖的浏览器 API。
 */

/** 最小 ResizeObserver 替身，满足组件库在 jsdom 中的存在性检查 */
class ResizeObserverMock {
  observe() {}

  unobserve() {}

  disconnect() {}
}

if (!('ResizeObserver' in globalThis)) {
  globalThis.ResizeObserver = ResizeObserverMock as typeof ResizeObserver
}

if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {}
}

// Reka UI 的 Select 依赖 Pointer Capture API；jsdom 未实现，补最小替身。
if (!Element.prototype.hasPointerCapture) {
  Element.prototype.hasPointerCapture = () => false
}

if (!Element.prototype.setPointerCapture) {
  Element.prototype.setPointerCapture = () => {}
}

if (!Element.prototype.releasePointerCapture) {
  Element.prototype.releasePointerCapture = () => {}
}
