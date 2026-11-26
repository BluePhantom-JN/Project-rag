import { Component, OnInit, inject, signal, ViewChild, ElementRef, AfterViewChecked } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { marked } from 'marked';
import { ChatService } from '../../../core/services/chat.service';
import { KnowledgeBaseService } from '../../../core/services/knowledge-base.service';
import { Conversation, Message, Citation } from '../../../core/models/chat.model';
import { KnowledgeBase } from '../../../core/models/knowledge-base.model';
import { CitationDrawerComponent } from '../../../shared/components/citation-drawer/citation-drawer.component';

@Component({
  selector: 'app-chat-view',
  standalone: true,
  imports: [CommonModule, FormsModule, CitationDrawerComponent],
  template: `
    <div class="chat-container">
      <!-- Conversation History Sidebar -->
      <aside class="conversations-sidebar">
        <div class="sidebar-top">
          <button class="new-chat-btn" (click)="startNewChat()">
            <span class="material-icons-round">add</span> New Conversation
          </button>
        </div>

        <div class="conv-list">
          @for (conv of conversations(); track conv.conversation_id) {
            <div
              class="conv-item"
              [class.active]="activeConv()?.conversation_id === conv.conversation_id"
              (click)="selectConversation(conv)"
            >
              <span class="material-icons-round conv-icon">chat_bubble_outline</span>
              <span class="conv-title">{{ conv.title || 'New Conversation' }}</span>
              <button
                class="conv-delete-btn"
                (click)="onDeleteConversation($event, conv)"
                title="Delete Conversation"
              >
                <span class="material-icons-round">delete_outline</span>
              </button>
            </div>
          } @empty {
            <div class="no-convs">
              <span>No conversations yet.</span>
            </div>
          }
        </div>
      </aside>

      <!-- Main Chat Area -->
      <main class="chat-main">
        <!-- Chat Header -->
        <header class="chat-topbar">
          <div class="chat-kb-select">
            <label for="kbSelect">Knowledge Base:</label>
            <select
              id="kbSelect"
              [(ngModel)]="selectedKbId"
              [disabled]="isStreaming() || (activeConv()?.messages?.length || 0) > 0"
              class="kb-dropdown"
            >
              @for (kb of knowledgeBases(); track kb.kb_id) {
                <option [value]="kb.kb_id">{{ kb.name }}</option>
              }
            </select>
          </div>

          <div class="topbar-info">
            <span class="badge badge-info">Gemini 2.0 Streaming</span>
            <span class="badge badge-success">Zero Hallucination Grounding</span>
          </div>
        </header>

        <!-- Message History Feed -->
        <div #scrollContainer class="messages-feed">
          @if (!activeConv() || (activeConv()?.messages?.length === 0 && !isStreaming())) {
            <div class="welcome-banner">
              <div class="welcome-icon">
                <span class="material-icons-round">smart_toy</span>
              </div>
              <h3>Enterprise Knowledge Intelligence</h3>
              <p>Ask questions grounded directly in your uploaded organization documents. Every response includes verified citation provenance.</p>
              
              <div class="sample-queries">
                <span class="sample-title">Try asking:</span>
                <button class="sample-btn" (click)="applySampleQuery('Summarize the primary architecture decisions and requirements.')">
                  "Summarize the primary architecture decisions and requirements."
                </button>
                <button class="sample-btn" (click)="applySampleQuery('What is the data retention and multi-tenant isolation policy?')">
                  "What is the data retention and multi-tenant isolation policy?"
                </button>
              </div>
            </div>
          }

          @for (msg of activeConv()?.messages; track msg.message_id) {
            <div class="message-wrapper" [ngClass]="msg.role">
              <div class="message-bubble">
                <div class="bubble-header">
                  <span class="sender-name">{{ msg.role === 'user' ? 'You' : 'EKIP Intelligence' }}</span>
                  <span class="timestamp">{{ msg.created_at | date:'shortTime' }}</span>
                </div>

                <!-- Message Content (Markdown Rendered) -->
                <div class="message-content" [innerHTML]="renderMarkdown(msg.content)"></div>

                <!-- Citation Badges -->
                @if (msg.citations && msg.citations.length > 0) {
                  <div class="citations-container">
                    <span class="citations-label">Verified Citations:</span>
                    <div class="citation-pills">
                      @for (cite of msg.citations; track cite.citation_id) {
                        <button
                          class="citation-pill"
                          (click)="openCitationDrawer(cite)"
                          title="Click to view verified source snippet"
                        >
                          <span class="material-icons-round cite-icon">source</span>
                          <span class="cite-text">SOURCE {{ cite.source_index }}: {{ cite.filename }}</span>
                          @if (cite.page_number) {
                            <span class="cite-page">p.{{ cite.page_number }}</span>
                          }
                        </button>
                      }
                    </div>
                  </div>
                }

                <!-- Assistant Message Footer: Metrics & Feedback -->
                @if (msg.role === 'assistant') {
                  <div class="bubble-footer">
                    <div class="metrics">
                      @if (msg.latency_ms) {
                        <span class="metric-pill">{{ msg.latency_ms }}ms</span>
                      }
                      @if (msg.tokens_used) {
                        <span class="metric-pill">{{ msg.tokens_used }} tokens</span>
                      }
                    </div>

                    <div class="feedback-actions">
                      <button
                        class="feedback-btn"
                        [class.active]="msg.feedback?.rating === 'positive'"
                        (click)="submitFeedback(msg, 'positive')"
                        title="Good answer"
                      >
                        <span class="material-icons-round">thumb_up</span>
                      </button>
                      <button
                        class="feedback-btn"
                        [class.active]="msg.feedback?.rating === 'negative'"
                        (click)="submitFeedback(msg, 'negative')"
                        title="Inaccurate or unhelpful"
                      >
                        <span class="material-icons-round">thumb_down</span>
                      </button>
                    </div>
                  </div>
                }
              </div>
            </div>
          }

          <!-- Live Streaming Message -->
          @if (isStreaming()) {
            <div class="message-wrapper assistant streaming">
              <div class="message-bubble">
                <div class="bubble-header">
                  <span class="sender-name">EKIP Intelligence</span>
                  <span class="streaming-indicator">
                    <span class="pulse-dot"></span> Generating...
                  </span>
                </div>

                <div class="message-content" [innerHTML]="renderMarkdown(streamingContent())"></div>

                @if (streamingCitations().length > 0) {
                  <div class="citations-container">
                    <span class="citations-label">Verified Citations:</span>
                    <div class="citation-pills">
                      @for (cite of streamingCitations(); track cite.citation_id) {
                        <button class="citation-pill" (click)="openCitationDrawer(cite)">
                          <span class="material-icons-round cite-icon">source</span>
                          <span class="cite-text">SOURCE {{ cite.source_index }}: {{ cite.filename }}</span>
                        </button>
                      }
                    </div>
                  </div>
                }
              </div>
            </div>
          }
        </div>

        <!-- Chat Input Form -->
        <footer class="chat-input-area">
          <form (ngSubmit)="sendMessage()" class="input-form">
            <textarea
              [(ngModel)]="userInput"
              name="userInput"
              rows="2"
              placeholder="Ask a question about your documents... (Shift+Enter for newline)"
              (keydown.enter)="onEnterPress($event)"
              [disabled]="isStreaming()"
              class="chat-textarea"
            ></textarea>

            <div class="form-bottom">
              <span class="input-hint">Answers are strictly grounded in document vectors. Citations are verified.</span>

              <div class="input-buttons">
                @if (isStreaming()) {
                  <button type="button" class="stop-btn" (click)="stopStreaming()">
                    <span class="material-icons-round">stop</span> Stop
                  </button>
                } @else {
                  <button type="submit" [disabled]="!userInput.trim() || !selectedKbId" class="send-btn">
                    <span class="material-icons-round">send</span> Send
                  </button>
                }
              </div>
            </div>
          </form>
        </footer>
      </main>

      <!-- Citation Detail Drawer -->
      <app-citation-drawer
        [citation]="activeCitation()"
        (close)="activeCitation.set(null)"
      ></app-citation-drawer>
    </div>
  `,
  styles: [`
    .chat-container {
      display: flex;
      height: calc(100vh - 64px);
      background: var(--bg-primary);
      overflow: hidden;
    }

    /* Conversations Sidebar */
    .conversations-sidebar {
      width: 280px;
      background: var(--bg-surface);
      border-right: 1px solid var(--border-color);
      display: flex;
      flex-direction: column;
      padding: 16px;
      gap: 16px;
    }

    .new-chat-btn {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      background: var(--accent-primary);
      color: white;
      border: none;
      border-radius: 8px;
      padding: 10px;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;

      &:hover { background: var(--accent-primary-hover); }
    }

    .conv-list {
      display: flex;
      flex-direction: column;
      gap: 4px;
      overflow-y: auto;
      flex: 1;
    }

    .conv-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      cursor: pointer;
      color: var(--text-secondary);
      font-size: 0.85rem;
      transition: all 0.15s ease;

      .conv-icon { font-size: 18px; color: var(--text-muted); }
      .conv-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

      .conv-delete-btn {
        background: transparent;
        border: none;
        color: var(--text-muted);
        cursor: pointer;
        padding: 2px;
        opacity: 0;
        transition: opacity 0.15s ease;

        &:hover { color: var(--accent-error); }
      }

      &:hover {
        background: var(--bg-surface-elevated);
        color: var(--text-primary);
        .conv-delete-btn { opacity: 1; }
      }

      &.active {
        background: rgba(59, 130, 246, 0.15);
        color: var(--accent-primary);
        border: 1px solid rgba(59, 130, 246, 0.3);
        .conv-icon { color: var(--accent-primary); }
        .conv-delete-btn { opacity: 1; }
      }
    }

    .no-convs {
      text-align: center;
      padding: 30px 0;
      color: var(--text-muted);
      font-size: 0.85rem;
    }

    /* Main Chat Layout */
    .chat-main {
      flex: 1;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }

    .chat-topbar {
      height: 56px;
      border-bottom: 1px solid var(--border-color);
      background: var(--bg-surface);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 24px;

      .chat-kb-select {
        display: flex;
        align-items: center;
        gap: 10px;

        label { font-size: 0.85rem; color: var(--text-secondary); font-weight: 500; }

        .kb-dropdown {
          background: var(--bg-surface-elevated);
          border: 1px solid var(--border-color);
          border-radius: 6px;
          padding: 6px 12px;
          color: var(--text-primary);
          font-size: 0.85rem;
          outline: none;
        }
      }

      .topbar-info {
        display: flex;
        gap: 8px;
      }
    }

    .messages-feed {
      flex: 1;
      overflow-y: auto;
      padding: 24px 32px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .welcome-banner {
      margin: auto;
      max-width: 600px;
      text-align: center;
      padding: 40px 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;

      .welcome-icon {
        width: 60px;
        height: 60px;
        background: linear-gradient(135deg, #3b82f6, #8b5cf6);
        border-radius: 16px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;

        span { font-size: 36px; }
      }

      h3 { margin: 0; font-size: 1.4rem; color: var(--text-primary); }
      p { margin: 0; font-size: 0.9rem; color: var(--text-secondary); line-height: 1.6; }

      .sample-queries {
        margin-top: 20px;
        display: flex;
        flex-direction: column;
        gap: 8px;
        width: 100%;

        .sample-title { font-size: 0.8rem; color: var(--text-muted); font-weight: 500; }

        .sample-btn {
          background: var(--bg-surface);
          border: 1px solid var(--border-color);
          border-radius: 8px;
          padding: 10px 14px;
          color: var(--text-secondary);
          font-size: 0.85rem;
          text-align: left;
          cursor: pointer;
          transition: all 0.15s ease;

          &:hover {
            border-color: var(--accent-primary);
            color: var(--text-primary);
            background: var(--bg-surface-elevated);
          }
        }
      }
    }

    .message-wrapper {
      display: flex;
      width: 100%;

      &.user {
        justify-content: flex-end;

        .message-bubble {
          background: #1e3a8a;
          border: 1px solid #2563eb;
          color: #f0fdf4;
          border-bottom-right-radius: 4px;
        }
      }

      &.assistant {
        justify-content: flex-start;

        .message-bubble {
          background: var(--bg-surface);
          border: 1px solid var(--border-color);
          color: var(--text-primary);
          border-bottom-left-radius: 4px;
        }
      }
    }

    .message-bubble {
      max-width: 80%;
      border-radius: 16px;
      padding: 18px 22px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);

      .bubble-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 0.75rem;

        .sender-name { font-weight: 600; color: var(--text-secondary); }
        .timestamp { color: var(--text-muted); }
      }

      .message-content {
        font-size: 0.95rem;
        line-height: 1.6;

        p { margin: 0 0 10px; &:last-child { margin-bottom: 0; } }
        code { background: rgba(0, 0, 0, 0.3); padding: 2px 6px; border-radius: 4px; font-size: 0.85rem; }
        pre { background: #0d1117; padding: 12px; border-radius: 8px; overflow-x: auto; }
      }
    }

    /* Citation Badges */
    .citations-container {
      margin-top: 8px;
      padding-top: 12px;
      border-top: 1px dashed var(--border-color);
      display: flex;
      flex-direction: column;
      gap: 8px;

      .citations-label { font-size: 0.75rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase; }

      .citation-pills {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }

      .citation-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(59, 130, 246, 0.12);
        border: 1px solid rgba(59, 130, 246, 0.35);
        color: #93c5fd;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 0.78rem;
        cursor: pointer;
        transition: all 0.15s ease;

        .cite-icon { font-size: 14px; }
        .cite-page { color: #60a5fa; font-weight: 600; }

        &:hover {
          background: rgba(59, 130, 246, 0.25);
          border-color: #60a5fa;
          transform: translateY(-1px);
        }
      }
    }

    .bubble-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 8px;
      border-top: 1px solid rgba(255, 255, 255, 0.05);

      .metrics {
        display: flex;
        gap: 6px;

        .metric-pill {
          font-size: 0.7rem;
          color: var(--text-muted);
          background: var(--bg-surface-elevated);
          padding: 2px 6px;
          border-radius: 4px;
          font-family: var(--font-mono);
        }
      }

      .feedback-actions {
        display: flex;
        gap: 4px;

        .feedback-btn {
          background: transparent;
          border: none;
          color: var(--text-muted);
          cursor: pointer;
          padding: 4px;
          border-radius: 4px;
          display: flex;

          span { font-size: 16px; }

          &:hover { color: var(--text-primary); background: var(--bg-surface-elevated); }
          &.active { color: var(--accent-primary); }
        }
      }
    }

    .streaming-indicator {
      display: flex;
      align-items: center;
      gap: 6px;
      color: var(--accent-primary);
      font-size: 0.75rem;

      .pulse-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: var(--accent-primary);
        animation: pulse 1s infinite;
      }
    }

    /* Input Footer Area */
    .chat-input-area {
      padding: 16px 24px 20px;
      background: var(--bg-surface);
      border-top: 1px solid var(--border-color);
    }

    .input-form {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .chat-textarea {
      background: var(--bg-surface-elevated);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 12px 16px;
      color: var(--text-primary);
      font-family: var(--font-sans);
      font-size: 0.95rem;
      resize: none;
      outline: none;
      line-height: 1.5;

      &:focus { border-color: var(--accent-primary); }
    }

    .form-bottom {
      display: flex;
      justify-content: space-between;
      align-items: center;

      .input-hint { font-size: 0.75rem; color: var(--text-muted); }

      .input-buttons {
        display: flex;
        gap: 8px;
      }

      .send-btn {
        display: flex;
        align-items: center;
        gap: 6px;
        background: var(--accent-primary);
        color: white;
        border: none;
        border-radius: 8px;
        padding: 8px 18px;
        font-size: 0.9rem;
        font-weight: 600;
        cursor: pointer;

        &:hover:not(:disabled) { background: var(--accent-primary-hover); }
        &:disabled { opacity: 0.5; cursor: not-allowed; }
      }

      .stop-btn {
        display: flex;
        align-items: center;
        gap: 6px;
        background: var(--accent-error);
        color: white;
        border: none;
        border-radius: 8px;
        padding: 8px 16px;
        font-size: 0.9rem;
        font-weight: 600;
        cursor: pointer;
      }
    }

    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.85); }
    }
  `]
})
export class ChatViewComponent implements OnInit, AfterViewChecked {
  private chatService = inject(ChatService);
  private kbService = inject(KnowledgeBaseService);

  @ViewChild('scrollContainer') private scrollContainer?: ElementRef;

  conversations = signal<Conversation[]>([]);
  activeConv = signal<Conversation | null>(null);
  knowledgeBases = signal<KnowledgeBase[]>([]);
  selectedKbId = '';

  userInput = '';
  isStreaming = signal<boolean>(false);
  streamingContent = signal<string>('');
  streamingCitations = signal<Citation[]>([]);
  activeCitation = signal<Citation | null>(null);

  private currentAbortController: AbortController | null = null;
  private shouldScroll = false;

  ngOnInit(): void {
    this.loadKnowledgeBases();
    this.loadConversations();
  }

  ngAfterViewChecked(): void {
    if (this.shouldScroll) {
      this.scrollToBottom();
      this.shouldScroll = false;
    }
  }

  private scrollToBottom(): void {
    if (this.scrollContainer) {
      this.scrollContainer.nativeElement.scrollTop = this.scrollContainer.nativeElement.scrollHeight;
    }
  }

  loadKnowledgeBases(): void {
    this.kbService.listKnowledgeBases().subscribe({
      next: (kbs) => {
        this.knowledgeBases.set(kbs);
        if (kbs.length > 0 && !this.selectedKbId) {
          this.selectedKbId = kbs[0].kb_id;
        }
      },
      error: () => {}
    });
  }

  loadConversations(): void {
    this.chatService.listConversations().subscribe({
      next: (convs) => {
        this.conversations.set(convs);
        if (convs.length > 0 && !this.activeConv()) {
          this.selectConversation(convs[0]);
        }
      },
      error: () => {}
    });
  }

  selectConversation(conv: Conversation): void {
    this.chatService.getConversation(conv.conversation_id).subscribe({
      next: (fullConv) => {
        this.activeConv.set(fullConv);
        this.selectedKbId = fullConv.kb_id;
        this.shouldScroll = true;
      },
      error: () => {}
    });
  }

  startNewChat(): void {
    if (!this.selectedKbId) return;

    this.chatService.createConversation({ kb_id: this.selectedKbId, title: 'New Conversation' }).subscribe({
      next: (newConv) => {
        this.conversations.update((list) => [newConv, ...list]);
        this.activeConv.set(newConv);
      },
      error: () => {}
    });
  }

  onDeleteConversation(event: MouseEvent, conv: Conversation): void {
    event.stopPropagation();
    if (!confirm('Delete this conversation?')) return;

    this.chatService.deleteConversation(conv.conversation_id).subscribe({
      next: () => {
        this.conversations.update((list) => list.filter((c) => c.conversation_id !== conv.conversation_id));
        if (this.activeConv()?.conversation_id === conv.conversation_id) {
          const remaining = this.conversations();
          if (remaining.length > 0) {
            this.selectConversation(remaining[0]);
          } else {
            this.activeConv.set(null);
          }
        }
      },
      error: () => {}
    });
  }

  applySampleQuery(text: string): void {
    this.userInput = text;
    this.sendMessage();
  }

  onEnterPress(event: Event): void {
    const keyEvent = event as KeyboardEvent;
    if (!keyEvent.shiftKey) {
      keyEvent.preventDefault();
      this.sendMessage();
    }
  }

  sendMessage(): void {
    const query = this.userInput.trim();
    if (!query || this.isStreaming()) return;

    let conv = this.activeConv();
    if (!conv) {
      // Auto-create conversation on first message
      this.chatService.createConversation({ kb_id: this.selectedKbId, title: query.substring(0, 40) }).subscribe({
        next: (created) => {
          this.conversations.update((l) => [created, ...l]);
          this.activeConv.set(created);
          this.dispatchStream(created.conversation_id, query);
        },
        error: () => {}
      });
      return;
    }

    this.dispatchStream(conv.conversation_id, query);
  }

  private dispatchStream(convId: string, query: string): void {
    // Optimistically append user message to thread
    const userMsg: Message = {
      message_id: 'temp-' + Date.now(),
      conversation_id: convId,
      role: 'user',
      content: query,
      created_at: new Date().toISOString()
    };

    this.activeConv.update((c) => {
      if (!c) return null;
      return { ...c, messages: [...(c.messages || []), userMsg] };
    });

    this.userInput = '';
    this.isStreaming.set(true);
    this.streamingContent.set('');
    this.streamingCitations.set([]);
    this.shouldScroll = true;

    this.currentAbortController = this.chatService.streamMessage(convId, query, {
      onToken: (token) => {
        this.streamingContent.update((c) => c + token);
        this.shouldScroll = true;
      },
      onCitations: (citations) => {
        this.streamingCitations.set(citations);
      },
      onMetadata: () => {},
      onDone: () => {
        this.finalizeAssistantMessage(convId);
      },
      onError: (err) => {
        console.error('SSE Stream error:', err);
        this.finalizeAssistantMessage(convId);
      }
    });
  }

  stopStreaming(): void {
    if (this.currentAbortController) {
      this.currentAbortController.abort();
      this.currentAbortController = null;
    }
    const conv = this.activeConv();
    if (conv) {
      this.finalizeAssistantMessage(conv.conversation_id);
    }
  }

  private finalizeAssistantMessage(convId: string): void {
    this.isStreaming.set(false);
    const content = this.streamingContent();
    const citations = this.streamingCitations();

    if (content) {
      const assistantMsg: Message = {
        message_id: 'asst-' + Date.now(),
        conversation_id: convId,
        role: 'assistant',
        content,
        citations,
        created_at: new Date().toISOString()
      };

      this.activeConv.update((c) => {
        if (!c) return null;
        return { ...c, messages: [...(c.messages || []), assistantMsg] };
      });
    }

    this.streamingContent.set('');
    this.streamingCitations.set([]);
    this.shouldScroll = true;
  }

  openCitationDrawer(citation: Citation): void {
    this.activeCitation.set(citation);
  }

  submitFeedback(msg: Message, rating: 'positive' | 'negative'): void {
    const conv = this.activeConv();
    if (!conv) return;

    this.chatService.submitFeedback(conv.conversation_id, msg.message_id, rating).subscribe({
      next: (feedback) => {
        msg.feedback = feedback;
      },
      error: () => {}
    });
  }

  renderMarkdown(text: string): string {
    if (!text) return '';
    try {
      return marked.parse(text) as string;
    } catch {
      return text;
    }
  }
}
