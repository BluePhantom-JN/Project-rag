import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { KnowledgeBaseService } from '../../../core/services/knowledge-base.service';
import { KnowledgeBase, CreateKBRequest } from '../../../core/models/knowledge-base.model';

@Component({
  selector: 'app-kb-list',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterModule],
  template: `
    <div class="kb-page">
      <div class="page-header">
        <div>
          <h2>Knowledge Bases</h2>
          <p class="subtitle">Manage multi-tenant document indexes, chunking parameters, and vector collections</p>
        </div>
        <button class="primary-btn" (click)="openCreateModal()">
          <span class="material-icons-round">add</span> New Knowledge Base
        </button>
      </div>

      <!-- KB Cards Grid -->
      <div class="kbs-grid">
        @for (kb of knowledgeBases(); track kb.kb_id) {
          <div class="kb-card">
            <div class="card-header">
              <div class="icon-wrap">
                <span class="material-icons-round">auto_stories</span>
              </div>
              <span class="badge badge-success">READY</span>
            </div>

            <div class="card-body">
              <h3>{{ kb.name }}</h3>
              <p class="kb-desc">{{ kb.description || 'Enterprise knowledge repository.' }}</p>

              <div class="config-summary">
                <div class="config-item">
                  <span class="cfg-label">Model:</span>
                  <span class="cfg-val font-mono text-xs">{{ kb.embedding_model }}</span>
                </div>
                <div class="config-item">
                  <span class="cfg-label">Strategy:</span>
                  <span class="cfg-val font-semibold">{{ kb.retrieval_config.retrieval_strategy || 'hybrid' }}</span>
                </div>
                <div class="config-item">
                  <span class="cfg-label">Chunk Size:</span>
                  <span class="cfg-val">{{ kb.chunking_config.chunk_size || 512 }} tokens</span>
                </div>
                <div class="config-item">
                  <span class="cfg-label">Top-K:</span>
                  <span class="cfg-val">{{ kb.retrieval_config.top_k || 5 }}</span>
                </div>
              </div>
            </div>

            <div class="card-footer">
              <a [routerLink]="['/knowledge-bases', kb.kb_id]" class="btn-tune">
                <span class="material-icons-round">tune</span> Configure
              </a>
              <button class="btn-delete" (click)="onDelete(kb)" title="Delete Knowledge Base">
                <span class="material-icons-round">delete</span>
              </button>
            </div>
          </div>
        } @empty {
          <div class="empty-wrap">
            <span class="material-icons-round">library_books</span>
            <p>No knowledge bases found. Create one to begin uploading documents.</p>
          </div>
        }
      </div>

      <!-- Create KB Modal -->
      @if (showModal()) {
        <div class="modal-backdrop" (click)="closeModal()">
          <div class="modal-card" (click)="$event.stopPropagation()">
            <div class="modal-header">
              <h3>Create New Knowledge Base</h3>
              <button class="close-btn" (click)="closeModal()">
                <span class="material-icons-round">close</span>
              </button>
            </div>

            <form [formGroup]="kbForm" (ngSubmit)="onCreate()" class="modal-form">
              <div class="form-group">
                <label for="name">Knowledge Base Name</label>
                <input
                  id="name"
                  type="text"
                  formControlName="name"
                  placeholder="e.g. Engineering Architecture Specs"
                  class="form-control"
                />
              </div>

              <div class="form-group">
                <label for="description">Description</label>
                <textarea
                  id="description"
                  formControlName="description"
                  placeholder="Short description of documents in this index..."
                  class="form-control textarea"
                ></textarea>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label for="strategy">Retrieval Strategy</label>
                  <select id="strategy" formControlName="retrieval_strategy" class="form-control">
                    <option value="hybrid">Hybrid (Dense + BM25 + RRF)</option>
                    <option value="dense">Dense Vector (Cosine ANN)</option>
                    <option value="sparse">Sparse Lexical (BM25)</option>
                  </select>
                </div>

                <div class="form-group">
                  <label for="reranker">Reranker</label>
                  <select id="reranker" formControlName="reranker_type" class="form-control">
                    <option value="gemini">Gemini LLM Cross-Encoder</option>
                    <option value="none">No-Op (RRF Score Only)</option>
                    <option value="mock">Calibrated Overlap (Mock)</option>
                  </select>
                </div>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label for="chunk_size">Chunk Size (tokens)</label>
                  <input
                    id="chunk_size"
                    type="number"
                    formControlName="chunk_size"
                    class="form-control"
                  />
                </div>

                <div class="form-group">
                  <label for="chunk_overlap">Chunk Overlap (tokens)</label>
                  <input
                    id="chunk_overlap"
                    type="number"
                    formControlName="chunk_overlap"
                    class="form-control"
                  />
                </div>
              </div>

              <div class="modal-actions">
                <button type="button" class="btn-cancel" (click)="closeModal()">Cancel</button>
                <button type="submit" [disabled]="kbForm.invalid || isCreating()" class="primary-btn">
                  @if (isCreating()) {
                    Creating...
                  } @else {
                    Create Knowledge Base
                  }
                </button>
              </div>
            </form>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    .kb-page {
      padding: 32px;
      display: flex;
      flex-direction: column;
      gap: 28px;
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
    }

    .primary-btn {
      display: flex;
      align-items: center;
      gap: 8px;
      background: var(--accent-primary);
      color: white;
      border: none;
      border-radius: 8px;
      padding: 10px 18px;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s ease;

      &:hover:not(:disabled) {
        background: var(--accent-primary-hover);
      }
      &:disabled {
        opacity: 0.6;
        cursor: not-allowed;
      }
    }

    .kbs-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
      gap: 24px;
    }

    .kb-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 24px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 20px;
      transition: all 0.2s ease;

      &:hover {
        border-color: var(--border-focus);
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
      }

      .card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;

        .icon-wrap {
          width: 40px;
          height: 40px;
          background: rgba(59, 130, 246, 0.15);
          color: #3b82f6;
          border-radius: 8px;
          display: flex;
          align-items: center;
          justify-content: center;
        }
      }

      .card-body {
        h3 {
          margin: 0 0 8px;
          font-size: 1.15rem;
          font-weight: 600;
          color: var(--text-primary);
        }

        .kb-desc {
          margin: 0 0 16px;
          font-size: 0.85rem;
          color: var(--text-secondary);
          line-height: 1.5;
        }

        .config-summary {
          display: flex;
          flex-direction: column;
          gap: 8px;
          background: var(--bg-surface-elevated);
          border-radius: 8px;
          padding: 12px;

          .config-item {
            display: flex;
            justify-content: space-between;
            font-size: 0.8rem;

            .cfg-label {
              color: var(--text-secondary);
            }
            .cfg-val {
              color: var(--text-primary);
            }
          }
        }
      }

      .card-footer {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding-top: 16px;
        border-top: 1px solid var(--border-color);

        .btn-tune {
          display: flex;
          align-items: center;
          gap: 6px;
          color: var(--accent-primary);
          text-decoration: none;
          font-size: 0.85rem;
          font-weight: 500;

          span { font-size: 18px; }
          &:hover { text-decoration: underline; }
        }

        .btn-delete {
          background: transparent;
          border: none;
          color: var(--text-muted);
          cursor: pointer;
          padding: 4px;

          &:hover { color: var(--accent-error); }
        }
      }
    }

    .empty-wrap {
      grid-column: 1 / -1;
      background: var(--bg-surface);
      border: 1px dashed var(--border-color);
      border-radius: 12px;
      padding: 60px;
      text-align: center;
      color: var(--text-muted);
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;

      span { font-size: 48px; }
    }

    /* Modal Backdrop */
    .modal-backdrop {
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      background: rgba(0, 0, 0, 0.7);
      backdrop-filter: blur(4px);
      z-index: 1000;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }

    .modal-card {
      width: 100%;
      max-width: 560px;
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.5);
      overflow: hidden;
    }

    .modal-header {
      padding: 20px 24px;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      justify-content: space-between;
      align-items: center;

      h3 {
        margin: 0;
        font-size: 1.2rem;
        font-weight: 600;
        color: var(--text-primary);
      }

      .close-btn {
        background: transparent;
        border: none;
        color: var(--text-secondary);
        cursor: pointer;
        padding: 4px;

        &:hover { color: var(--text-primary); }
      }
    }

    .modal-form {
      padding: 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }

    .form-group {
      display: flex;
      flex-direction: column;
      gap: 6px;
      flex: 1;

      label {
        font-size: 0.85rem;
        font-weight: 500;
        color: var(--text-secondary);
      }

      .form-control {
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 10px 12px;
        color: var(--text-primary);
        font-size: 0.9rem;
        outline: none;

        &:focus {
          border-color: var(--accent-primary);
        }

        &.textarea {
          resize: vertical;
          min-height: 70px;
        }
      }
    }

    .form-row {
      display: flex;
      gap: 16px;
    }

    .modal-actions {
      display: flex;
      justify-content: flex-end;
      gap: 12px;
      margin-top: 12px;

      .btn-cancel {
        background: transparent;
        border: 1px solid var(--border-color);
        color: var(--text-secondary);
        padding: 10px 18px;
        border-radius: 8px;
        cursor: pointer;

        &:hover { background: var(--bg-surface-elevated); color: var(--text-primary); }
      }
    }
  `]
})
export class KbListComponent implements OnInit {
  private kbService = inject(KnowledgeBaseService);
  private fb = inject(FormBuilder);

  knowledgeBases = signal<KnowledgeBase[]>([]);
  showModal = signal<boolean>(false);
  isCreating = signal<boolean>(false);

  kbForm = this.fb.group({
    name: ['', [Validators.required, Validators.minLength(3)]],
    description: [''],
    retrieval_strategy: ['hybrid', Validators.required],
    reranker_type: ['gemini', Validators.required],
    chunk_size: [512, [Validators.required, Validators.min(64)]],
    chunk_overlap: [64, [Validators.required, Validators.min(0)]]
  });

  ngOnInit(): void {
    this.loadKBs();
  }

  loadKBs(): void {
    this.kbService.listKnowledgeBases().subscribe({
      next: (kbs) => this.knowledgeBases.set(kbs),
      error: () => {}
    });
  }

  openCreateModal(): void {
    this.kbForm.reset({
      name: '',
      description: '',
      retrieval_strategy: 'hybrid',
      reranker_type: 'gemini',
      chunk_size: 512,
      chunk_overlap: 64
    });
    this.showModal.set(true);
  }

  closeModal(): void {
    this.showModal.set(false);
  }

  onCreate(): void {
    if (this.kbForm.invalid) return;

    this.isCreating.set(true);
    const val = this.kbForm.value;

    const payload: CreateKBRequest = {
      name: val.name!,
      description: val.description || undefined,
      chunk_size: Number(val.chunk_size),
      chunk_overlap: Number(val.chunk_overlap),
      retrieval_strategy: val.retrieval_strategy as any,
      reranker_type: val.reranker_type as any
    };

    this.kbService.createKnowledgeBase(payload).subscribe({
      next: () => {
        this.isCreating.set(false);
        this.closeModal();
        this.loadKBs();
      },
      error: () => {
        this.isCreating.set(false);
      }
    });
  }

  onDelete(kb: KnowledgeBase): void {
    if (!confirm(`Are you sure you want to delete "${kb.name}"? This removes all vector records and indexed chunks.`)) {
      return;
    }
    this.kbService.deleteKnowledgeBase(kb.kb_id).subscribe({
      next: () => this.loadKBs(),
      error: () => {}
    });
  }
}
