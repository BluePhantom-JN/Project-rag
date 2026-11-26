import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { RetrieveResponse, RetrievalPlaygroundRequest } from '../models/retrieval.model';
import { ApiResponse } from '../models/api-response.model';

@Injectable({
  providedIn: 'root'
})
export class RetrievalService {
  private http = inject(HttpClient);

  searchKnowledgeBase(req: RetrievalPlaygroundRequest): Observable<RetrieveResponse> {
    const payload = {
      query: req.query,
      top_k: req.top_k || 5,
      retrieval_strategy: req.retrieval_strategy || 'hybrid',
      dense_weight: req.dense_weight,
      sparse_weight: req.sparse_weight,
      use_reranker: req.use_reranker
    };

    return this.http.post<ApiResponse<RetrieveResponse>>(`/api/v1/retrieval/kb/${req.kb_id}`, payload).pipe(
      map((res) => res.data)
    );
  }

  hybridSearchPlayground(kbId: string, query: string, topK: number = 5): Observable<RetrieveResponse> {
    return this.http.post<ApiResponse<RetrieveResponse>>('/api/v1/retrieval/hybrid-search', {
      kb_id: kbId,
      query,
      top_k: topK
    }).pipe(
      map((res) => res.data)
    );
  }

  denseSearchPlayground(kbId: string, query: string, topK: number = 5): Observable<RetrieveResponse> {
    return this.http.post<ApiResponse<RetrieveResponse>>('/api/v1/retrieval/search', {
      kb_id: kbId,
      query,
      top_k: topK
    }).pipe(
      map((res) => res.data)
    );
  }
}
