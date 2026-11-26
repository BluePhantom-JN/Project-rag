import { FileSizePipe } from './file-size.pipe';

describe('FileSizePipe', () => {
  let pipe: FileSizePipe;

  beforeEach(() => {
    pipe = new FileSizePipe();
  });

  it('should return 0 B for null, undefined, or zero', () => {
    expect(pipe.transform(null)).toBe('0 B');
    expect(pipe.transform(undefined)).toBe('0 B');
    expect(pipe.transform(0)).toBe('0 B');
  });

  it('should format bytes', () => {
    expect(pipe.transform(500)).toBe('500 B');
  });

  it('should format kilobytes', () => {
    expect(pipe.transform(1024)).toBe('1 KB');
    expect(pipe.transform(2048)).toBe('2 KB');
  });

  it('should format megabytes', () => {
    expect(pipe.transform(1024 * 1024 * 5.5)).toBe('5.5 MB');
  });

  it('should format gigabytes', () => {
    expect(pipe.transform(1024 * 1024 * 1024 * 2)).toBe('2 GB');
  });
});
