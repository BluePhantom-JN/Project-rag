import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import {
  Conversation,
  Message,
  Citation,
  Feedback,
  CreateConversationRequest
} from '../models/chat.model';
import { ApiResponse } from '../models/api-response.model';
import { AuthService } from './auth.service';
import { toConversation, toCitation, toFeedbackRating, toMessage } from './api-adapters';

export interface StreamCallbacks {
  onToken: (token: string) => void;
  onCitations: (citations: Citation[]) => void;
  onMetadata: (meta: any) => void;
  onDone: () => void;
  onError: (err: any) => void;
}

@Injectable({
  providedIn: 'root'
})
export class ChatService {
  private http = inject(HttpClient);
  private authService = inject(AuthService);

  listConversations(kbId?: string): Observable<Conversation[]> {
    const url = kbId ? `/api/v1/chat/conversations?kb_id=${kbId}` : '/api/v1/chat/conversations';
    return this.http.get<ApiResponse<any[]>>(url).pipe(
      map((res) => (res.data || []).map(toConversation))
    );
  }

  getConversation(convId: string): Observable<Conversation> {
    return this.http.get<ApiResponse<any>>(`/api/v1/chat/conversations/${convId}`).pipe(
      map((res) => toConversation(res.data))
    );
  }

  createConversation(req: CreateConversationRequest): Observable<Conversation> {
    return this.http.post<ApiResponse<any>>('/api/v1/chat/conversations', req).pipe(
      map((res) => toConversation(res.data))
    );
  }

  deleteConversation(convId: string): Observable<boolean> {
    return this.http.delete<ApiResponse<{ deleted: boolean }>>(`/api/v1/chat/conversations/${convId}`).pipe(
      map((res) => res.success)
    );
  }

  submitFeedback(convId: string, msgId: string, rating: 'positive' | 'negative', comment?: string): Observable<Feedback> {
    return this.http.post<ApiResponse<any>>(`/api/v1/chat/conversations/${convId}/messages/${msgId}/feedback`, {
      rating: toFeedbackRating(rating),
      comment
    }).pipe(
      map((res) => ({ ...res.data, rating, submitted_at: res.data?.created_at }) as Feedback)
    );
  }

  /**
   * Stream RAG response token-by-token via Server-Sent Events (SSE).
   * Returns an AbortController instance allowing immediate cancellation by the client.
   */
  streamMessage(
    convId: string,
    content: string,
    callbacks: StreamCallbacks
  ): AbortController {
    const abortController = new AbortController();
    const token = this.authService.getAccessToken();
    const orgId = this.authService.getActiveOrgId();

    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'Accept': 'text/event-stream'
    };

    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    if (orgId) {
      headers['X-Organization-ID'] = orgId;
    }

    fetch(`/api/v1/chat/conversations/${convId}/messages`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ content }),
      signal: abortController.signal
    })
      .then(async (response) => {
        if (!response.ok) {
          const errText = await response.text();
          throw new Error(`HTTP ${response.status}: ${errText}`);
        }

        const reader = response.body?.getReader();
        if (!reader) {
          throw new Error('Response body has no readable stream.');
        }

        const decoder = new TextDecoder('utf-8');
        let buffer = '';

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n\n');
          // Keep incomplete event data in the buffer
          buffer = lines.pop() || '';

          for (const chunk of lines) {
            if (!chunk.trim()) continue;

            let eventType = 'message';
            let dataStr = '';

            const subLines = chunk.split('\n');
            for (const subLine of subLines) {
              if (subLine.startsWith('event: ')) {
                eventType = subLine.substring(7).trim();
              } else if (subLine.startsWith('data: ')) {
                dataStr = subLine.substring(6).trim();
              }
            }

            if (!dataStr) continue;

            try {
              const data = JSON.parse(dataStr);
              switch (eventType) {
                case 'token':
                  callbacks.onToken(data.content || '');
                  break;
                case 'citations':
                  callbacks.onCitations((data.citations || []).map(toCitation));
                  break;
                case 'metadata':
                  callbacks.onMetadata(data);
                  break;
                case 'done':
                  callbacks.onDone();
                  break;
                case 'error':
                  callbacks.onError(data);
                  break;
                default:
                  if (data.content) {
                    callbacks.onToken(data.content);
                  }
                  break;
              }
            } catch (err) {
              console.warn('Failed to parse SSE event data chunk:', dataStr, err);
            }
          }
        }

        callbacks.onDone();
      })
      .catch((err) => {
        if (err.name !== 'AbortError') {
          callbacks.onError(err);
        }
      });

    return abortController;
  }
}
