import { describe, expect, it } from 'vitest';
import { captureScript, readCapture } from '../src/lib/pageCapture';

describe('browser page capture hand-back', () => {
  it('builds a script that reports to the refused capture host with its id', () => {
    const s = captureScript('c42', '/* html2canvas */');
    expect(s).toContain('"c42"');
    expect(s).toContain('https://primnox-capture.invalid/#');
    expect(s).toContain('/* html2canvas */');
  });

  it('decodes a picture sent back for the right id', () => {
    const data = 'data:image/jpeg;base64,' + btoa('abc');
    const got = readCapture(encodeURIComponent(`c1:${data}`), 'c1');
    expect(got).toBeInstanceOf(Blob);
    expect((got as Blob).type).toBe('image/jpeg');
    expect((got as Blob).size).toBe(3);
  });

  it('ignores another capture and reports page errors', () => {
    expect(readCapture(encodeURIComponent('c2:data:image/jpeg;base64,YQ=='), 'c1')).toBeNull();
    const err = readCapture(encodeURIComponent('c1:error:tainted canvas'), 'c1');
    expect(err).toBeInstanceOf(Error);
    expect((err as Error).message).toContain('tainted canvas');
    expect(readCapture(encodeURIComponent('c1:not a picture'), 'c1')).toBeInstanceOf(Error);
  });
});
