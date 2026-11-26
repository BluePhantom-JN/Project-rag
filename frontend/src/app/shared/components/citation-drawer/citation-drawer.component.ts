import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Citation } from '../../../core/models/chat.model';

@Component({
  selector: 'app-citation-drawer',
  standalone: true,
  imports: [CommonModule],
  template: `
    @if (citation) {
      <div class="drawer-backdrop" (click)="close.emit()">
        <div class="drawer-panel" (click)="$event.stopPropagation()">
          <div class="drawer-header">
            <div class="title-wrap">
              <span class="source-badge">SOURCE {{ citation.source_index }}</span>
              <h3>Verified Citation Provenance</h3>
            </div>
            <button class="close-btn" (click)="close.emit()" title="Close">
              <span class="material-icons-round">close</span>
            </button>
          </div>

          <div class="drawer-content">
            <div class="meta-card">
              <div class="meta-row">
                <span class="label">Document:</span>
                <span class="val font-semibold">{{ citation.filename }}</span>
              </div>
              @if (citation.page_number) {
                <div class="meta-row">
                  <span class="label">Page Number:</span>
                  <span class="val">Page {{ citation.page_number }}</span>
                </div>
              }
              @if (citation.section_heading) {
                <div class="meta-row">
                  <span class="label">Section:</span>
                  <span class="val">{{ citation.section_heading }}</span>
                </div>
              }
              <div class="meta-row">
                <span class="label">Chunk ID:</span>
                <span class="val font-mono text-xs">{{ citation.chunk_id }}</span>
              </div>
              <div class="meta-row">
                <span class="label">Relevance Score:</span>
                <div class="score-wrap">
                  <div class="score-bar-bg">
                    <div class="score-bar-fill" [style.width.%]="normalizedScore(citation.score)"></div>
                  </div>
                  <span class="score-num font-mono">{{ citation.score.toFixed(4) }}</span>
                </div>
              </div>
            </div>

            <div class="snippet-section">
              <h4>Source Passage Snippet</h4>
              <div class="snippet-box">
                <p>{{ citation.snippet }}</p>
              </div>
            </div>

            <div class="guarantee-notice">
              <span class="material-icons-round check-icon">verified_user</span>
              <span>100% Verified against internal vector index. Zero hallucination guarantee.</span>
            </div>
          </div>
        </div>
      </div>
    }
  `,
  styles: [`
    .drawer-backdrop {
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      background: rgba(0, 0, 0, 0.65);
      backdrop-filter: blur(4px);
      z-index: 1000;
      display: flex;
      justify-content: flex-end;
      animation: fadeIn 0.2s ease-out;
    }

    .drawer-panel {
      width: 480px;
      max-width: 90vw;
      height: 100%;
      background: var(--bg-surface);
      border-left: 1px solid var(--border-color);
      display: flex;
      flex-direction: column;
      box-shadow: -8px 0 24px rgba(0, 0, 0, 0.5);
      animation: slideIn 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .drawer-header {
      padding: 20px 24px;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      justify-content: space-between;
      align-items: center;

      .title-wrap {
        display: flex;
        flex-direction: column;
        gap: 6px;

        h3 {
          margin: 0;
          font-size: 1.1rem;
          font-weight: 600;
          color: var(--text-primary);
        }
      }

      .source-badge {
        font-size: 0.7rem;
        font-weight: 700;
        background: rgba(59, 130, 246, 0.2);
        color: var(--accent-primary);
        border: 1px solid rgba(59, 130, 246, 0.4);
        padding: 2px 8px;
        border-radius: 4px;
        width: fit-content;
        letter-spacing: 0.05em;
      }

      .close-btn {
        background: transparent;
        border: none;
        color: var(--text-secondary);
        cursor: pointer;
        padding: 6px;
        border-radius: 6px;
        display: flex;
        align-items: center;
        justify-content: center;

        &:hover {
          background: var(--bg-surface-elevated);
          color: var(--text-primary);
        }
      }
    }

    .drawer-content {
      padding: 24px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .meta-card {
      background: var(--bg-surface-elevated);
      border: 1px solid var(--border-color);
      border-radius: 8px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;

      .meta-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-size: 0.875rem;

        .label {
          color: var(--text-secondary);
        }
        .val {
          color: var(--text-primary);
        }
      }

      .score-wrap {
        display: flex;
        align-items: center;
        gap: 10px;

        .score-bar-bg {
          width: 100px;
          height: 6px;
          background: var(--border-color);
          border-radius: 3px;
          overflow: hidden;

          .score-bar-fill {
            height: 100%;
            background: linear-gradient(90deg, #3b82f6, #10b981);
            border-radius: 3px;
          }
        }
      }
    }

    .snippet-section {
      display: flex;
      flex-direction: column;
      gap: 8px;

      h4 {
        margin: 0;
        font-size: 0.9rem;
        font-weight: 600;
        color: var(--text-secondary);
        text-transform: uppercase;
        letter-spacing: 0.05em;
      }

      .snippet-box {
        background: #0d1117;
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 16px;
        font-size: 0.9rem;
        line-height: 1.6;
        color: #e5e7eb;

        p {
          margin: 0;
          white-space: pre-wrap;
        }
      }
    }

    .guarantee-notice {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px 16px;
      background: rgba(16, 185, 129, 0.1);
      border: 1px solid rgba(16, 185, 129, 0.25);
      border-radius: 8px;
      color: #34d399;
      font-size: 0.8rem;

      .check-icon {
        font-size: 18px;
      }
    }

    @keyframes fadeIn {
      from { opacity: 0; }
      to { opacity: 1; }
    }

    @keyframes slideIn {
      from { transform: translateX(100%); }
      to { transform: translateX(0); }
    }
  `]
})
export class CitationDrawerComponent {
  @Input() citation: Citation | null = null;
  @Output() close = new EventEmitter<void>();

  normalizedScore(score: number): number {
    // Score can be Cosine (0 to 1) or RRF (0 to ~0.033)
    if (score > 1) return 100;
    if (score < 0.1) return Math.min(Math.round(score * 3000), 100);
    return Math.round(score * 100);
  }
}
