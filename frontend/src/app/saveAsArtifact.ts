import { createContext, useContext } from 'react';

/* Saving something a reply drew (a diagram) as an artifact of the open chat.
 * Provided by the chat view, which knows the chat and can open the panel;
 * absent everywhere else, so the button only shows where it can work. */
export type SaveAsArtifact = (title: string, kind: 'svg' | 'mermaid' | 'html' | 'markdown', content: string) => Promise<void>;
export const SaveAsArtifactContext = createContext<SaveAsArtifact | null>(null);
export const useSaveAsArtifact = () => useContext(SaveAsArtifactContext);
