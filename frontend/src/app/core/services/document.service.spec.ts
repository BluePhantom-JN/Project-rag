import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { DocumentService } from './document.service';
import { Document } from '../models/document.model';

describe('DocumentService', () => {
  let service: DocumentService;
  let httpTesting: HttpTestingController;

  const mockDoc: Document = {
    doc_id: 'doc-1',
    org_id: 'org-1',
    kb_id: 'kb-1',
    filename: 'architecture.pdf',
    content_type: 'application/pdf',
    file_size: 1048576,
    status: 'indexed',
    chunk_count: 24,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        DocumentService,
        provideHttpClient(),
        provideHttpClientTesting()
      ]
    });
    service = TestBed.inject(DocumentService);
    httpTesting = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpTesting.verify();
  });

  it('should list documents with kb_id filter', () => {
    service.listDocuments('kb-1').subscribe((docs) => {
      expect(docs.length).toBe(1);
      expect(docs[0].filename).toBe('architecture.pdf');
    });

    const req = httpTesting.expectOne('/api/v1/documents?kb_id=kb-1');
    expect(req.request.method).toBe('GET');
    req.flush({ success: true, data: [mockDoc] });
  });

  it('should upload document with FormData', () => {
    const file = new File(['dummy content'], 'test.txt', { type: 'text/plain' });

    service.uploadDocument('kb-1', file).subscribe((res) => {
      expect(res.doc_id).toBe('doc-1');
      expect(res.status).toBe('pending');
    });

    const req = httpTesting.expectOne('/api/v1/documents/upload');
    expect(req.request.method).toBe('POST');
    expect(req.request.body instanceof FormData).toBe(true);
    req.flush({
      success: true,
      data: { doc_id: 'doc-1', filename: 'test.txt', status: 'pending', message: 'Accepted' }
    });
  });

  it('should delete document by id', () => {
    service.deleteDocument('doc-1').subscribe((res) => {
      expect(res).toBe(true);
    });

    const req = httpTesting.expectOne('/api/v1/documents/doc-1');
    expect(req.request.method).toBe('DELETE');
    req.flush({ success: true, data: { deleted: true } });
  });
});
