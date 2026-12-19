import { hostname,platform,release } from 'node:os';
import type { AgentConfig } from '../config/index.ts';
export function identity(config:AgentConfig){return {deviceName:config.deviceName||hostname(),operatingSystem:`${platform()} ${release()}`,agentVersion:'0.1.0'};}
