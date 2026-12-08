import { describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import { ArtifactFrame, MAX_VIDEO_BYTES } from '../src';

/* A motion-graphics page records itself and posts the file to the app, which
 * saves it. Only a video, only from this frame's own page. */

function mount() {
  const onVideo = vi.fn();
  const { container } = render(<ArtifactFrame html="<p>hi</p>" title="Flow" onSave={onVideo} />);
  const frame = container.querySelector('iframe') as HTMLIFrameElement;
  const post = (data: unknown, source: Window | null = frame.contentWindow) =>
    window.dispatchEvent(new MessageEvent('message', { data, source }));
  return { onVideo, post };
}

describe('ArtifactFrame: a page hands over a video it recorded', () => {
  it('passes an mp4 from its own page, with its name', () => {
    const { onVideo, post } = mount();
    post({ pnxVideo: new Blob(['x'], { type: 'video/mp4' }), name: 'How a request flows' });
    expect(onVideo).toHaveBeenCalledTimes(1);
    expect(onVideo.mock.calls[0][1]).toBe('How a request flows');
  });

  it('passes webm too', () => {
    const { onVideo, post } = mount();
    post({ pnxVideo: new Blob(['x'], { type: 'video/webm' }) });
    expect(onVideo).toHaveBeenCalledTimes(1);
    expect(onVideo.mock.calls[0][1]).toBe('recording');
  });

  it('passes audio a music page recorded', () => {
    const { onVideo, post } = mount();
    post({ pnxAudio: new Blob(['x'], { type: 'audio/webm' }), name: 'Late night' });
    post({ pnxAudio: new Blob(['x'], { type: 'audio/mp4' }) });
    expect(onVideo).toHaveBeenCalledTimes(2);
  });

  it('ignores anything that is not a video or audio file', () => {
    const { onVideo, post } = mount();
    post({ pnxVideo: new Blob(['<script>'], { type: 'text/html' }) });
    post({ pnxVideo: new Blob(['x'], { type: 'application/octet-stream' }) });
    post({ pnxVideo: new Blob([], { type: 'video/mp4' }) });
    post({ pnxVideo: 'video/mp4' });
    post({ pnxAudio: new Blob(['x'], { type: 'image/svg+xml' }) });
    expect(onVideo).not.toHaveBeenCalled();
  });

  it('ignores the same message from any other window', () => {
    const { onVideo, post } = mount();
    post({ pnxVideo: new Blob(['x'], { type: 'video/mp4' }) }, window);
    post({ pnxVideo: new Blob(['x'], { type: 'video/mp4' }) }, null);
    expect(onVideo).not.toHaveBeenCalled();
  });

  it('caps the size', () => {
    expect(MAX_VIDEO_BYTES).toBeGreaterThan(100 * 1024 * 1024);
  });
});
