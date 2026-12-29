import { Handle, Position, type NodeProps } from '@xyflow/react';
import { portsForType, type PipelineNodeData } from '../../lib/pipeline';

export default function PipelineNodeView({ data, selected }: NodeProps) {
  const node = data as PipelineNodeData;
  const ports = portsForType(node.nodeType);
  return (
    <div className={`pipeline-node ${selected ? 'selected' : ''}`}>
      {ports.inputs.map((port) => (
        <Handle
          key={port}
          id={port}
          type="target"
          position={Position.Left}
          className="pipeline-handle target"
          style={port === 'right' ? { top: '70%' } : port === 'left' ? { top: '30%' } : undefined}
        />
      ))}
      <div className="pipeline-node-body">
        <strong>{node.label}</strong>
        <span>{node.nodeType.replace(/_/g, ' ')}</span>
      </div>
      {ports.outputs.map((port) => (
        <Handle key={port} id={port} type="source" position={Position.Right} className="pipeline-handle source" />
      ))}
    </div>
  );
}
