import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { Document, DocumentUploadResponse } from '../models/document.model';
import { ApiResponse } from '../models/api-response.model';
import { toDocument, toUploadResponse } from './api-adapters';

@Injectable({
  providedIn: 'root'
})
export class DocumentService {
  private http = inject(HttpClient);

  listDocuments(kbId?: string): Observable<Document[]> {
    const url = kbId ? `/api/v1/documents?kb_id=${kbId}` : '/api/v1/documents';
    return this.http.get<ApiResponse<any[]>>(url).pipe(
      map((res) => (res.data || []).map(toDocument))
    );
  }

  getDocument(docId: string): Observable<Document> {
    return this.http.get<ApiResponse<any>>(`/api/v1/documents/${docId}`).pipe(
      map((res) => toDocument(res.data))
    );
  }

  uploadDocument(kbId: string, file: File): Observable<DocumentUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);

    return this.http.post<ApiResponse<any>>(`/api/v1/knowledge-bases/${kbId}/documents`, formData).pipe(
      map((res) => toUploadResponse(res.data))
    );
  }

  deleteDocument(docId: string): Observable<boolean> {
    return this.http.delete<ApiResponse<{ deleted: boolean }>>(`/api/v1/documents/${docId}`).pipe(
      map((res) => res.success)
    );
  }
}
