import { describe, expect, it } from 'vitest';
import { fileCategory, fileIconKey, fileKindLabel, formatBytes } from '../src/lib/files';

/* The backend classifies an upload by extension into a coarse `kind`
   (assets/service.py::_EXT_KIND). These tests pin the UI's reading of those
   kinds, so a Library tab or icon never disagrees with what the server stored. */
describe('fileCategory', () => {
  it('files office formats, PDFs and plain text under Documents', () => {
    for (const kind of ['pdf', 'docx', 'pptx', 'xlsx', 'text']) {
      expect(fileCategory(kind)).toBe('Documents');
    }
  });

  it('keeps images and code in their own tabs', () => {
    expect(fileCategory('image')).toBe('Images');
    expect(fileCategory('code')).toBe('Code');
  });

  it('puts everything else, including kinds it has never seen, under Others', () => {
    for (const kind of ['archive', 'audio', 'video', 'other', 'something-new']) {
      expect(fileCategory(kind)).toBe('Others');
    }
  });
});

describe('fileKindLabel', () => {
  it('names office formats the way people do', () => {
    expect(fileKindLabel('pptx', 'deck.pptx')).toBe('PowerPoint');
    expect(fileKindLabel('docx', 'essay.docx')).toBe('Word');
    expect(fileKindLabel('xlsx', 'sheet.xlsx')).toBe('Excel');
  });

  /* "text" covers .txt, .md and .csv on the backend. Calling a CSV "Text"
     hides the one fact that matters about it. */
  it('uses the extension to tell apart files the backend lumps together', () => {
    expect(fileKindLabel('text', 'notes.md')).toBe('Markdown');
    expect(fileKindLabel('text', 'times.csv')).toBe('CSV');
    expect(fileKindLabel('text', 'log.txt')).toBe('Text');
    expect(fileKindLabel('code', 'scraper.py')).toBe('Python');
    expect(fileKindLabel('code', 'index.ts')).toBe('Code');
  });

  it('falls back to "File" rather than echoing an internal kind', () => {
    expect(fileKindLabel('other', 'mystery.bin')).toBe('File');
  });
});

describe('fileIconKey', () => {
  it('picks the most specific icon the extension allows', () => {
    expect(fileIconKey('text', 'a.md')).toBe('markdown');
    expect(fileIconKey('text', 'a.csv')).toBe('csv');
    expect(fileIconKey('xlsx', 'a.xlsx')).toBe('csv');
    expect(fileIconKey('code', 'a.py')).toBe('python');
    expect(fileIconKey('pdf', 'a.pdf')).toBe('pdf');
    expect(fileIconKey('docx', 'a.docx')).toBe('word');
    expect(fileIconKey('image', 'a.png')).toBe('image');
    expect(fileIconKey('archive', 'a.zip')).toBe('zip');
    expect(fileIconKey('pptx', 'a.pptx')).toBe('powerpoint');
  });
});

describe('formatBytes', () => {
  it('reads like a file manager', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(4096)).toBe('4 KB');
    expect(formatBytes(1_150_000)).toBe('1.1 MB');
    expect(formatBytes(84 * 1024 * 1024)).toBe('84 MB');
  });
});
