import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { KnowledgeBase, CreateKBRequest, UpdateKBRequest } from '../models/knowledge-base.model';
import { ApiResponse } from '../models/api-response.model';
import { toKnowledgeBase, toKBRequestBody } from './api-adapters';

@Injectable({
  providedIn: 'root'
})
export class KnowledgeBaseService {
  private http = inject(HttpClient);

  listKnowledgeBases(): Observable<KnowledgeBase[]> {
    return this.http.get<ApiResponse<any[]>>('/api/v1/knowledge-bases').pipe(
      map((res) => (res.data || []).map(toKnowledgeBase))
    );
  }

  getKnowledgeBase(kbId: string): Observable<KnowledgeBase> {
    return this.http.get<ApiResponse<any>>(`/api/v1/knowledge-bases/${kbId}`).pipe(
      map((res) => toKnowledgeBase(res.data))
    );
  }

  createKnowledgeBase(payload: CreateKBRequest): Observable<KnowledgeBase> {
    return this.http.post<ApiResponse<any>>('/api/v1/knowledge-bases', toKBRequestBody(payload)).pipe(
      map((res) => toKnowledgeBase(res.data))
    );
  }

  updateKnowledgeBase(kbId: string, payload: UpdateKBRequest): Observable<KnowledgeBase> {
    return this.http.put<ApiResponse<any>>(`/api/v1/knowledge-bases/${kbId}`, toKBRequestBody(payload)).pipe(
      map((res) => toKnowledgeBase(res.data))
    );
  }

  deleteKnowledgeBase(kbId: string): Observable<boolean> {
    return this.http.delete<ApiResponse<{ deleted: boolean }>>(`/api/v1/knowledge-bases/${kbId}`).pipe(
      map((res) => res.success)
    );
  }
}
