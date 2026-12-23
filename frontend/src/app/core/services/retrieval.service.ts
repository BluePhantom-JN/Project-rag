import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { RetrieveResponse, RetrievalPlaygroundRequest } from '../models/retrieval.model';
import { ApiResponse } from '../models/api-response.model';
import { toRetrieveResponse } from './api-adapters';

@Injectable({
  providedIn: 'root'
})
export class RetrievalService {
  private http = inject(HttpClient);

  searchKnowledgeBase(req: RetrievalPlaygroundRequest): Observable<RetrieveResponse> {
    const payload = {
      query: req.query,
      top_k: req.top_k || 5,
      strategy: req.retrieval_strategy || 'hybrid'
    };
    const t0 = performance.now();

    return this.http.post<ApiResponse<any>>(`/api/v1/retrieval/kb/${req.kb_id}`, payload).pipe(
      map((res) => toRetrieveResponse(res.data, t0))
    );
  }

  hybridSearchPlayground(kbId: string, query: string, topK: number = 5): Observable<RetrieveResponse> {
    const t0 = performance.now();
    return this.http.post<ApiResponse<any>>(`/api/v1/retrieval/hybrid-search?kb_id=${encodeURIComponent(kbId)}`, {
      query,
      top_k: topK
    }).pipe(
      map((res) => toRetrieveResponse(res.data, t0))
    );
  }

  denseSearchPlayground(kbId: string, query: string, topK: number = 5): Observable<RetrieveResponse> {
    const t0 = performance.now();
    return this.http.post<ApiResponse<any>>(`/api/v1/retrieval/search?kb_id=${encodeURIComponent(kbId)}`, {
      query,
      top_k: topK
    }).pipe(
      map((res) => toRetrieveResponse(res.data, t0))
    );
  }
}
