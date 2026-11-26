import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { KnowledgeBaseService } from './knowledge-base.service';
import { KnowledgeBase } from '../models/knowledge-base.model';

describe('KnowledgeBaseService', () => {
  let service: KnowledgeBaseService;
  let httpTesting: HttpTestingController;

  const mockKb: KnowledgeBase = {
    kb_id: 'kb-test-1',
    org_id: 'org-1',
    name: 'Test Knowledge Base',
    description: 'A test KB',
    embedding_model: 'text-embedding-004',
    embedding_dimension: 768,
    chunking_config: { chunk_size: 512, chunk_overlap: 64, strategy: 'fixed' },
    retrieval_config: {
      top_k: 5,
      similarity_threshold: 0.7,
      retrieval_strategy: 'hybrid',
      hybrid_weights: { dense_weight: 0.5, sparse_weight: 0.5 },
      reranker_type: 'gemini',
      rerank_top_n: 5
    },
    status: 'ready',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        KnowledgeBaseService,
        provideHttpClient(),
        provideHttpClientTesting()
      ]
    });
    service = TestBed.inject(KnowledgeBaseService);
    httpTesting = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpTesting.verify();
  });

  it('should list knowledge bases', () => {
    service.listKnowledgeBases().subscribe((kbs) => {
      expect(kbs.length).toBe(1);
      expect(kbs[0].name).toBe('Test Knowledge Base');
    });

    const req = httpTesting.expectOne('/api/v1/knowledge-bases');
    expect(req.request.method).toBe('GET');
    req.flush({ success: true, data: [mockKb] });
  });

  it('should get knowledge base by ID', () => {
    service.getKnowledgeBase('kb-test-1').subscribe((kb) => {
      expect(kb.kb_id).toBe('kb-test-1');
    });

    const req = httpTesting.expectOne('/api/v1/knowledge-bases/kb-test-1');
    expect(req.request.method).toBe('GET');
    req.flush({ success: true, data: mockKb });
  });

  it('should create knowledge base', () => {
    service.createKnowledgeBase({ name: 'New KB' }).subscribe((kb) => {
      expect(kb.name).toBe('Test Knowledge Base');
    });

    const req = httpTesting.expectOne('/api/v1/knowledge-bases');
    expect(req.request.method).toBe('POST');
    req.flush({ success: true, data: mockKb });
  });

  it('should delete knowledge base', () => {
    service.deleteKnowledgeBase('kb-test-1').subscribe((success) => {
      expect(success).toBe(true);
    });

    const req = httpTesting.expectOne('/api/v1/knowledge-bases/kb-test-1');
    expect(req.request.method).toBe('DELETE');
    req.flush({ success: true, data: { deleted: true } });
  });
});
