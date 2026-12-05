/** Modal for approval requests during a run. */

interface Props {
  estimate: string;
  onApprove: () => void;
  onDecline: () => void;
}

export default function ApprovalModal({ estimate, onApprove, onDecline }: Props) {
  return (
    <div className="modal-overlay" role="dialog" aria-label="Approval required">
      <div className="modal-content">
        <h3>Approval Required</h3>
        <p>This step requires additional resources.</p>
        <p>Estimated cost: <strong>{estimate}</strong></p>
        <div className="modal-actions">
          <button type="button" onClick={onApprove}>Approve</button>
          <button type="button" onClick={onDecline} className="btn-secondary">Decline</button>
        </div>
      </div>
    </div>
  );
}
