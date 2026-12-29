import { configure } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";

class Observer { observe() {} unobserve() {} disconnect() {} }
globalThis.ResizeObserver ??= Observer as unknown as typeof ResizeObserver;

// The first lazily loaded page also imports the chart library, which is slow on a cold start.
configure({ asyncUtilTimeout: 5000 });
