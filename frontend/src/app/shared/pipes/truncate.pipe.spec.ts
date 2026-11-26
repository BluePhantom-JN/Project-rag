import { TruncatePipe } from './truncate.pipe';

describe('TruncatePipe', () => {
  let pipe: TruncatePipe;

  beforeEach(() => {
    pipe = new TruncatePipe();
  });

  it('should return empty string for null or undefined', () => {
    expect(pipe.transform(null)).toBe('');
    expect(pipe.transform(undefined)).toBe('');
  });

  it('should not truncate string shorter than limit', () => {
    expect(pipe.transform('Hello World', 20)).toBe('Hello World');
  });

  it('should truncate string longer than limit and append trail', () => {
    expect(pipe.transform('Enterprise Knowledge Platform', 10)).toBe('Enterprise...');
  });

  it('should support custom trail characters', () => {
    expect(pipe.transform('Enterprise Knowledge Platform', 10, '---')).toBe('Enterprise---');
  });
});
