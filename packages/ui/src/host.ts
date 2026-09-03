import { createContext, useContext } from 'react';
import type { AssetVersions } from './types';

/* The components render in two apps with different backends: the desktop
   talks to a loopback HTTP server, the web build talks to an encrypted
   coordination plane. Everything they need from a host is named here, so a
   component never imports an app's client. */
export interface UiHost {
  /** base URL for asset/preview/download links; '' when the host serves none */
  apiBase: string;
  retry(turnId: string): Promise<unknown>;
  resolvePermission(requestId: string, choice: string): Promise<unknown>;
  /* Answering a question the model asked. Separate from resolvePermission even
     though the desktop backend happens to resolve both through the same route:
     a permission is the user allowing something about to run, a question is
     the model admitting a gap, and `types.ts` keeps them apart for the reducer's
     sake. A host that shares a transport can map both here; one that only
     supports permissions can no-op this without pretending questions work. */
  answerQuestion(questionId: string, choice: string): Promise<unknown>;
  workspace(id: string, version?: number): Promise<unknown>;
  revert(id: string, version: number): Promise<unknown>;
  preview(id: string): Promise<unknown>;
  assetVersions(id: string): Promise<AssetVersions>;
  revertAsset(id: string, version: number): Promise<unknown>;
}

/* A host that cannot do something supplies a no-op for it rather than the
   component branching on which app it is in. A component asking "is there a
   backend behind me" would have to know both apps to answer, and the answer
   would be wrong the moment a third one exists; the app that DOES know says so
   once, here, by leaving a method as it found it. This default also means a
   component rendered with no provider at all — a story, a test, a screenshot —
   still mounts instead of throwing on the first press. */
export const noopHost: UiHost = {
  apiBase: '',
  async retry() {},
  async resolvePermission() {},
  async answerQuestion() {},
  async workspace() {},
  async revert() {},
  async preview() {},
  async assetVersions() {
    return { versions: [], head: '', retention: 'history' };
  },
  async revertAsset() {},
};

export const HostContext = createContext<UiHost>(noopHost);

export const useHost = (): UiHost => useContext(HostContext);
