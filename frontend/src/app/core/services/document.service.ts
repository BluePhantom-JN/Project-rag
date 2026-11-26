import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { Document, DocumentUploadResponse } from '../models/document.model';
import { ApiResponse } from '../models/api-response.model';

@Injectable({
  providedIn: 'root'
})
export class DocumentService {
  private http = inject(HttpClient);

  listDocuments(kbId?: string): Observable<Document[]> {
    const url = kbId ? `/api/v1/documents?kb_id=${kbId}` : '/api/v1/documents';
    return this.http.get<ApiResponse<Document[]>>(url).pipe(
      map((res) => res.data || [])
    );
  }

  getDocument(docId: string): Observable<Document> {
    return this.http.get<ApiResponse<Document>>(`/api/v1/documents/${docId}`).pipe(
      map((res) => res.data)
    );
  }

  uploadDocument(kbId: string, file: File): Observable<DocumentUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('kb_id', kbId);

    return this.http.post<ApiResponse<DocumentUploadResponse>>('/api/v1/documents/upload', formData).pipe(
      map((res) => res.data)
    );
  }

  deleteDocument(docId: string): Observable<boolean> {
    return this.http.delete<ApiResponse<{ deleted: boolean }>>(`/api/v1/documents/${docId}`).pipe(
      map((res) => res.success)
    );
  }
}
