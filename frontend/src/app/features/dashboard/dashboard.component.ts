import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { KnowledgeBaseService } from '../../core/services/knowledge-base.service';
import { DocumentService } from '../../core/services/document.service';
import { KnowledgeBase } from '../../core/models/knowledge-base.model';
import { Document } from '../../core/models/document.model';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule, RouterModule],
  template: `
    <div class="dashboard-page">
      <div class="page-header">
        <div>
          <h2>Platform Overview</h2>
          <p class="subtitle">Multi-tenant RAG operations for {{ authService.activeOrg()?.name || 'Active Tenant' }}</p>
        </div>
        <div class="header-badges">
          <span class="badge badge-success">
            <span class="material-icons-round">check_circle</span> Qdrant Ready
          </span>
          <span class="badge badge-info">
            <span class="material-icons-round">bolt</span> Gemini 2.0 Flash
          </span>
        </div>
      </div>

      <!-- Metric Stat Cards -->
      <div class="metrics-grid">
        <div class="metric-card">
          <div class="metric-icon kb-icon">
            <span class="material-icons-round">auto_stories</span>
          </div>
          <div class="metric-details">
            <span class="metric-val">{{ knowledgeBases().length }}</span>
            <span class="metric-label">Knowledge Bases</span>
          </div>
        </div>

        <div class="metric-card">
          <div class="metric-icon doc-icon">
            <span class="material-icons-round">description</span>
          </div>
          <div class="metric-details">
            <span class="metric-val">{{ documents().length }}</span>
            <span class="metric-label">Indexed Documents</span>
          </div>
        </div>

        <div class="metric-card">
          <div class="metric-icon chunk-icon">
            <span class="material-icons-round">view_timeline</span>
          </div>
          <div class="metric-details">
            <span class="metric-val">{{ totalChunks() }}</span>
            <span class="metric-label">Indexed Chunks</span>
          </div>
        </div>

        <div class="metric-card">
          <div class="metric-icon tenant-icon">
            <span class="material-icons-round">domain</span>
          </div>
          <div class="metric-details">
            <span class="metric-val text-sm">{{ authService.activeOrg()?.slug || 'default' }}</span>
            <span class="metric-label">Active Organization ID</span>
          </div>
        </div>
      </div>

      <!-- Quick Action Cards -->
      <div class="quick-actions-section">
        <h3>Operational Workflows</h3>
        <div class="actions-grid">
          <a routerLink="/chat" class="action-card">
            <div class="action-header">
              <span class="material-icons-round action-icon chat-color">smart_toy</span>
              <span class="material-icons-round arrow">arrow_forward</span>
            </div>
            <h4>Conversational RAG Chat</h4>
            <p>Query your knowledge base with multi-turn memory, Gemini streaming, and zero-hallucination citation provenance.</p>
          </a>

          <a routerLink="/playground" class="action-card">
            <div class="action-header">
              <span class="material-icons-round action-icon play-color">travel_explore</span>
              <span class="material-icons-round arrow">arrow_forward</span>
            </div>
            <h4>Retrieval Playground</h4>
            <p>Inspect and diagnose Dense Cosine ANN vs BM25 Sparse vs Reciprocal Rank Fusion (RRF) candidate rankings.</p>
          </a>

          <a routerLink="/documents" class="action-card">
            <div class="action-header">
              <span class="material-icons-round action-icon doc-color">upload_file</span>
              <span class="material-icons-round arrow">arrow_forward</span>
            </div>
            <h4>Ingest Documents</h4>
            <p>Upload PDF, DOCX, TXT, CSV, or Markdown files through the Kafka async processing pipeline.</p>
          </a>

          <a routerLink="/knowledge-bases" class="action-card">
            <div class="action-header">
              <span class="material-icons-round action-icon kb-color">tune</span>
              <span class="material-icons-round arrow">arrow_forward</span>
            </div>
            <h4>Configure Retrieval</h4>
            <p>Tune chunk sizes, overlap windows, top-K oversampling, hybrid weights, and Gemini reranker parameters.</p>
          </a>
        </div>
      </div>

      <!-- Recent Knowledge Bases Overview -->
      <div class="recent-kbs-section">
        <div class="section-top">
          <h3>Active Knowledge Bases</h3>
          <a routerLink="/knowledge-bases" class="view-all-link">Manage all</a>
        </div>

        @if (knowledgeBases().length === 0) {
          <div class="empty-state">
            <span class="material-icons-round empty-icon">folder_open</span>
            <p>No knowledge bases created yet in this organization.</p>
            <a routerLink="/knowledge-bases" class="primary-btn">Create Knowledge Base</a>
          </div>
        } @else {
          <div class="kb-table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Knowledge Base</th>
                  <th>Embedding Model</th>
                  <th>Strategy</th>
                  <th>Top-K</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (kb of knowledgeBases(); track kb.kb_id) {
                  <tr>
                    <td class="font-semibold">{{ kb.name }}</td>
                    <td><span class="font-mono text-xs">{{ kb.embedding_model }}</span></td>
                    <td><span class="badge badge-info">{{ kb.retrieval_config.retrieval_strategy || 'hybrid' }}</span></td>
                    <td>{{ kb.retrieval_config.top_k || 5 }}</td>
                    <td><span class="badge badge-success">READY</span></td>
                    <td>
                      <a [routerLink]="['/knowledge-bases', kb.kb_id]" class="table-link">Configure</a>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>
    </div>
  `,
  styles: [`
    .dashboard-page {
      padding: 32px;
      display: flex;
      flex-direction: column;
      gap: 32px;
      overflow-y: auto;
    }

    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: center;

      h2 {
        margin: 0 0 6px;
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--text-primary);
      }

      .subtitle {
        margin: 0;
        font-size: 0.875rem;
        color: var(--text-secondary);
      }

      .header-badges {
        display: flex;
        gap: 10px;
      }
    }

    .metrics-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 20px;
    }

    .metric-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 20px;
      display: flex;
      align-items: center;
      gap: 16px;

      .metric-icon {
        width: 48px;
        height: 48px;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;

        span {
          font-size: 24px;
        }

        &.kb-icon {
          background: rgba(59, 130, 246, 0.15);
          color: #3b82f6;
        }
        &.doc-icon {
          background: rgba(16, 185, 129, 0.15);
          color: #10b981;
        }
        &.chunk-icon {
          background: rgba(139, 92, 246, 0.15);
          color: #8b5cf6;
        }
        &.tenant-icon {
          background: rgba(245, 158, 11, 0.15);
          color: #f59e0b;
        }
      }

      .metric-details {
        display: flex;
        flex-direction: column;

        .metric-val {
          font-size: 1.5rem;
          font-weight: 700;
          color: var(--text-primary);

          &.text-sm {
            font-size: 1rem;
            word-break: break-all;
          }
        }

        .metric-label {
          font-size: 0.8rem;
          color: var(--text-secondary);
        }
      }
    }

    .quick-actions-section {
      display: flex;
      flex-direction: column;
      gap: 16px;

      h3 {
        margin: 0;
        font-size: 1.1rem;
        font-weight: 600;
        color: var(--text-primary);
      }

      .actions-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
        gap: 20px;
      }

      .action-card {
        background: var(--bg-surface);
        border: 1px solid var(--border-color);
        border-radius: 12px;
        padding: 24px;
        text-decoration: none;
        transition: all 0.2s ease;
        display: flex;
        flex-direction: column;
        gap: 8px;

        &:hover {
          transform: translateY(-2px);
          border-color: var(--border-focus);
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);

          .arrow {
            transform: translateX(4px);
            color: var(--accent-primary);
          }
        }

        .action-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 8px;

          .action-icon {
            font-size: 28px;

            &.chat-color { color: #3b82f6; }
            &.play-color { color: #8b5cf6; }
            &.doc-color { color: #10b981; }
            &.kb-color { color: #f59e0b; }
          }

          .arrow {
            color: var(--text-muted);
            transition: all 0.2s ease;
          }
        }

        h4 {
          margin: 0;
          font-size: 1rem;
          font-weight: 600;
          color: var(--text-primary);
        }

        p {
          margin: 0;
          font-size: 0.85rem;
          color: var(--text-secondary);
          line-height: 1.5;
        }
      }
    }

    .recent-kbs-section {
      display: flex;
      flex-direction: column;
      gap: 16px;

      .section-top {
        display: flex;
        justify-content: space-between;
        align-items: center;

        h3 {
          margin: 0;
          font-size: 1.1rem;
          font-weight: 600;
          color: var(--text-primary);
        }

        .view-all-link {
          color: var(--accent-primary);
          text-decoration: none;
          font-size: 0.875rem;

          &:hover {
            text-decoration: underline;
          }
        }
      }
    }

    .empty-state {
      background: var(--bg-surface);
      border: 1px dashed var(--border-color);
      border-radius: 12px;
      padding: 48px;
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;

      .empty-icon {
        font-size: 48px;
        color: var(--text-muted);
      }

      p {
        margin: 0;
        color: var(--text-secondary);
      }

      .primary-btn {
        background: var(--accent-primary);
        color: white;
        padding: 8px 16px;
        border-radius: 6px;
        text-decoration: none;
        font-size: 0.875rem;
        font-weight: 500;
      }
    }

    .kb-table-wrap {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      overflow: hidden;
    }

    .data-table {
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 0.875rem;

      th {
        padding: 12px 16px;
        background: var(--bg-surface-elevated);
        color: var(--text-secondary);
        font-weight: 600;
        border-bottom: 1px solid var(--border-color);
      }

      td {
        padding: 14px 16px;
        border-bottom: 1px solid var(--border-color);
        color: var(--text-primary);
      }

      tr:last-child td {
        border-bottom: none;
      }

      .table-link {
        color: var(--accent-primary);
        text-decoration: none;
        font-weight: 500;

        &:hover {
          text-decoration: underline;
        }
      }
    }
  `]
})
export class DashboardComponent implements OnInit {
  authService = inject(AuthService);
  private kbService = inject(KnowledgeBaseService);
  private docService = inject(DocumentService);

  knowledgeBases = signal<KnowledgeBase[]>([]);
  documents = signal<Document[]>([]);
  totalChunks = signal<number>(0);

  ngOnInit(): void {
    this.loadData();
  }

  private loadData(): void {
    this.kbService.listKnowledgeBases().subscribe({
      next: (kbs) => this.knowledgeBases.set(kbs),
      error: () => {}
    });

    this.docService.listDocuments().subscribe({
      next: (docs) => {
        this.documents.set(docs);
        const sum = docs.reduce((acc, d) => acc + (d.chunk_count || 0), 0);
        this.totalChunks.set(sum);
      },
      error: () => {}
    });
  }
}
