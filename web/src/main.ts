import { mount } from "svelte";
import App from "./App.svelte";
import type { WorkbenchData } from "./workbench-data";
import "./workbench.css";

export function mountWorkbench(target: HTMLElement, data: WorkbenchData) {
  return mount(App, { target, props: { data } });
}
