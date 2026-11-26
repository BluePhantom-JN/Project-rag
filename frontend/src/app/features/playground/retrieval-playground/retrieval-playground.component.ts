import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RetrievalService } from '../../../core/services/retrieval.service';
import { KnowledgeBaseService } from '../../../core/services/knowledge-base.service';
import { RetrieveResponse, ScoredChunk } from '../../../core/models/retrieval.model';
import { KnowledgeBase } from '../../../core/models/knowledge-base.model';

@Component({
  selector: 'app-retrieval-playground',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="playground-page">
      <div class="page-header">
        <div>
          <h2>Retrieval & Ranking Playground</h2>
          <p class="subtitle">Diagnostic workbench to inspect Dense Cosine ANN, BM25 Lexical, and Reciprocal Rank Fusion results</p>
        </div>
      </div>

      <!-- Query Form -->
      <div class="query-card">
        <form (ngSubmit)="onSearch()" class="query-form">
          <div class="search-input-row">
            <div class="input-wrap">
              <span class="material-icons-round search-icon">search</span>
              <input
                type="text"
                [(ngModel)]="searchQuery"
                name="searchQuery"
                placeholder="Enter diagnostic search query to retrieve document vectors..."
                class="query-input"
              />
            </div>
            <button type="submit" [disabled]="!searchQuery.trim() || !selectedKbId || isSearching()" class="search-btn">
              @if (isSearching()) {
                <span class="spinner"></span> Searching...
              } @else {
                Execute Retrieval
              }
            </button>
          </div>

          <!-- Parameters Toolbar -->
          <div class="params-toolbar">
            <div class="param-item">
              <label>Target Knowledge Base:</label>
              <select [(ngModel)]="selectedKbId" name="selectedKbId" class="toolbar-select">
                @for (kb of knowledgeBases(); track kb.kb_id) {
                  <option [value]="kb.kb_id">{{ kb.name }}</option>
                }
              </select>
            </div>

            <div class="param-item">
              <label>Strategy:</label>
              <select [(ngModel)]="selectedStrategy" name="selectedStrategy" class="toolbar-select">
                <option value="hybrid">Hybrid (Dense + BM25 + RRF)</option>
                <option value="dense">Dense Vector Only (Cosine)</option>
                <option value="sparse">Sparse Vector Only (BM25)</option>
              </select>
            </div>

            <div class="param-item">
              <label>Top-K Candidates: <span class="val-num font-mono">{{ topK }}</span></label>
              <input
                type="range"
                min="1"
                max="20"
                step="1"
                [(ngModel)]="topK"
                name="topK"
                class="toolbar-range"
              />
            </div>

            <div class="param-item checkbox-item">
              <label class="checkbox-label">
                <input type="checkbox" [(ngModel)]="useReranker" name="useReranker" />
                <span>Apply Cross-Encoder Reranker</span>
              </label>
            </div>
          </div>
        </form>
      </div>

      <!-- Results Area -->
      @if (results(); as res) {
        <div class="results-header">
          <div class="stats">
            <span class="stats-label">Retrieved <strong>{{ res.results.length }}</strong> chunks</span>
            <span class="stats-badge font-mono">{{ res.latency_ms }} ms latency</span>
            <span class="stats-badge strategy-badge">{{ res.strategy | uppercase }}</span>
          </div>
        </div>

        <div class="chunks-list">
          @for (chunk of res.results; track chunk.chunk_id; let idx = $index) {
            <div class="chunk-card">
              <div class="chunk-header">
                <div class="rank-badge">
                  <span class="rank-num">#{{ idx + 1 }}</span>
                  <span class="doc-title">{{ chunk.metadata?.filename || 'Document' }}</span>
                  @if (chunk.metadata?.page_number) {
                    <span class="page-tag">Page {{ chunk.metadata?.page_number }}</span>
                  }
                  @if (chunk.metadata?.section_heading) {
                    <span class="section-tag">{{ chunk.metadata?.section_heading }}</span>
                  }
                </div>

                <div class="score-display">
                  <span class="score-label">Score:</span>
                  <span class="score-val font-mono">{{ chunk.score.toFixed(4) }}</span>
                </div>
              </div>

              <div class="chunk-body">
                <p>{{ chunk.text }}</p>
              </div>

              <div class="chunk-footer">
                <span class="chunk-id font-mono text-xs">ID: {{ chunk.chunk_id }}</span>
              </div>
            </div>
          } @empty {
            <div class="no-results">
              <span class="material-icons-round">search_off</span>
              <p>No document chunks matched your query.</p>
            </div>
          }
        </div>
      }
    </div>
  `,
  styles: [`
    .playground-page {
      padding: 32px;
      display: flex;
      flex-direction: column;
      gap: 24px;
      overflow-y: auto;
    }

    .page-header {
      h2 { margin: 0 0 6px; font-size: 1.5rem; font-weight: 700; color: var(--text-primary); }
      .subtitle { margin: 0; font-size: 0.875rem; color: var(--text-secondary); }
    }

    .query-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 24px;
    }

    .query-form {
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .search-input-row {
      display: flex;
      gap: 12px;

      .input-wrap {
        flex: 1;
        position: relative;
        display: flex;
        align-items: center;

        .search-icon {
          position: absolute;
          left: 14px;
          color: var(--text-muted);
          font-size: 22px;
        }

        .query-input {
          width: 100%;
          background: var(--bg-surface-elevated);
          border: 1px solid var(--border-color);
          border-radius: 8px;
          padding: 12px 14px 12px 46px;
          color: var(--text-primary);
          font-size: 0.95rem;
          outline: none;

          &:focus { border-color: var(--accent-primary); }
        }
      }

      .search-btn {
        display: flex;
        align-items: center;
        gap: 8px;
        background: var(--accent-primary);
        color: white;
        border: none;
        border-radius: 8px;
        padding: 0 24px;
        font-size: 0.95rem;
        font-weight: 600;
        cursor: pointer;

        &:hover:not(:disabled) { background: var(--accent-primary-hover); }
        &:disabled { opacity: 0.6; cursor: not-allowed; }
      }
    }

    .params-toolbar {
      display: flex;
      flex-wrap: wrap;
      gap: 24px;
      padding-top: 16px;
      border-top: 1px solid var(--border-color);

      .param-item {
        display: flex;
        align-items: center;
        gap: 10px;

        label { font-size: 0.85rem; color: var(--text-secondary); }
        .val-num { color: var(--accent-primary); font-weight: 600; }

        .toolbar-select {
          background: var(--bg-surface-elevated);
          border: 1px solid var(--border-color);
          border-radius: 6px;
          padding: 6px 12px;
          color: var(--text-primary);
          font-size: 0.85rem;
          outline: none;
        }

        .toolbar-range {
          width: 100px;
          accent-color: var(--accent-primary);
        }

        &.checkbox-item {
          .checkbox-label {
            display: flex;
            align-items: center;
            gap: 8px;
            cursor: pointer;
            font-size: 0.85rem;
            color: var(--text-primary);

            input { accent-color: var(--accent-primary); cursor: pointer; }
          }
        }
      }
    }

    .results-header {
      display: flex;
      justify-content: space-between;
      align-items: center;

      .stats {
        display: flex;
        align-items: center;
        gap: 12px;
        font-size: 0.875rem;
        color: var(--text-secondary);

        .stats-badge {
          background: var(--bg-surface);
          border: 1px solid var(--border-color);
          padding: 3px 8px;
          border-radius: 6px;
          font-size: 0.75rem;

          &.strategy-badge { color: var(--accent-rrf); font-weight: 600; }
        }
      }
    }

    .chunks-list {
      display: flex;
      flex-direction: column;
      gap: 16px;
    }

    .chunk-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      transition: border-color 0.15s ease;

      &:hover { border-color: var(--border-focus); }

      .chunk-header {
        display: flex;
        justify-content: space-between;
        align-items: center;

        .rank-badge {
          display: flex;
          align-items: center;
          gap: 10px;

          .rank-num {
            background: rgba(59, 130, 246, 0.2);
            color: var(--accent-primary);
            font-weight: 700;
            font-size: 0.85rem;
            padding: 2px 8px;
            border-radius: 6px;
          }

          .doc-title { font-weight: 600; color: var(--text-primary); font-size: 0.95rem; }
          .page-tag, .section-tag {
            font-size: 0.75rem;
            background: var(--bg-surface-elevated);
            color: var(--text-secondary);
            padding: 2px 6px;
            border-radius: 4px;
          }
        }

        .score-display {
          display: flex;
          align-items: center;
          gap: 6px;

          .score-label { font-size: 0.75rem; color: var(--text-muted); }
          .score-val { color: #34d399; font-weight: 600; font-size: 0.85rem; }
        }
      }

      .chunk-body {
        p {
          margin: 0;
          font-size: 0.9rem;
          color: #e5e7eb;
          line-height: 1.6;
          white-space: pre-wrap;
        }
      }

      .chunk-footer {
        color: var(--text-muted);
      }
    }

    .no-results {
      background: var(--bg-surface);
      border: 1px dashed var(--border-color);
      border-radius: 12px;
      padding: 60px;
      text-align: center;
      color: var(--text-muted);
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;

      span { font-size: 40px; }
      p { margin: 0; }
    }

    .spinner {
      width: 14px;
      height: 14px;
      border: 2px solid rgba(255, 255, 255, 0.3);
      border-top-color: white;
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
    }

    @keyframes spin {
      to { transform: rotate(360deg); }
    }
  `]
})
export class RetrievalPlaygroundComponent implements OnInit {
  private retrievalService = inject(RetrievalService);
  private kbService = inject(KnowledgeBaseService);

  knowledgeBases = signal<KnowledgeBase[]>([]);
  results = signal<RetrieveResponse | null>(null);

  searchQuery = '';
  selectedKbId = '';
  selectedStrategy: 'hybrid' | 'dense' | 'sparse' = 'hybrid';
  topK = 5;
  useReranker = true;
  isSearching = signal<boolean>(false);

  ngOnInit(): void {
    this.loadKnowledgeBases();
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

  onSearch(): void {
    if (!this.searchQuery.trim() || !this.selectedKbId) return;

    this.isSearching.set(true);

    this.retrievalService.searchKnowledgeBase({
      kb_id: this.selectedKbId,
      query: this.searchQuery,
      top_k: this.topK,
      retrieval_strategy: this.selectedStrategy,
      use_reranker: this.useReranker
    }).subscribe({
      next: (res) => {
        this.results.set(res);
        this.isSearching.set(false);
      },
      error: () => {
        this.isSearching.set(false);
      }
    });
  }
}
