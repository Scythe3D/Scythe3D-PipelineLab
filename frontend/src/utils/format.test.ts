import { describe, expect, it } from 'vitest';

import { formatBytes, formatCell, formatCount, shortHash } from './format';

describe('formatters', () => {
  it('formats bytes', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(5 * 1024 * 1024)).toBe('5 MB');
  });

  it('formats counts', () => {
    expect(formatCount(1234567)).toBe('1,234,567');
  });

  it('shortens hashes', () => {
    expect(shortHash('abcdef1234567890', 8)).toBe('abcdef12…');
  });

  it('formats preview cells', () => {
    expect(formatCell(null)).toBe('∅');
    expect(formatCell(true)).toBe('true');
    expect(formatCell({ a: 1 })).toBe('{"a":1}');
  });
});
