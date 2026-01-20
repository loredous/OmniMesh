# Meshtastic Backbone Bridge: Architecture Overview

## System Design

### Three-Layer Architecture

- **Access Layer**: Meshtastic nodes forming local mesh islands (typically 1-3 hops)
- **Bridge Layer**: Raspberry Pi devices with both Meshtastic and Meshcore radios attached
- **Backbone Layer**: Meshcore (or IP) network connecting bridge nodes

### Primary Goals

- Bridge distant Meshtastic mesh islands together
- Extend effective mesh range beyond typical 3-hop limitation using reliable backbone
- Maintain original Meshtastic node IDs throughout transit
- Selectively forward traffic to prevent backbone saturation

## Packet Classification

Bridge nodes inspect incoming Meshtastic packets and categorize them:

- **Local-only**: Routing discovery, node info requests, traceroutes
  - Never forwarded to backbone
- **Backbone-eligible**: Direct messages, selective position reports, critical telemetry
  - Candidates for backbone forwarding based on policy
- **Broadcast**: General channel messages
  - Limited forwarding with strict rate controls

## Duplicate Suppression

Each bridge node maintains a **seen packet cache**:
- Tracks: packet ID + source + payload hash
- TTL: 5-10 minutes
- Purpose: Prevents packet storms when multiple bridge nodes hear the same transmission

**Process**:
1. Before forwarding to backbone, check seen cache
2. If packet already processed, drop immediately
3. Otherwise, add to cache and proceed with forwarding logic

## Backbone Routing Protocol

### Reactive Routing Approach

Bridge nodes maintain a **location cache**:
- Maps Meshtastic node IDs to last known bridge node
- Timeout entries after 15-30 minutes of inactivity

### Route Discovery for Direct Messages

When a direct message arrives for an unknown destination:

1. Issue **route request** across backbone (controlled flood with hop limit)
2. Bridge nodes that have heard the destination reply with **route reply**
3. Cache the discovered path for future messages
4. Subsequent messages to same destination use cached route

### Broadcast/Position Forwarding

- Simple controlled flooding across backbone
- Strict hop limit to prevent excessive propagation
- Rate limiting for position updates

## Meshtastic Hop Count Handling

When injecting packets from backbone back into Meshtastic mesh:

- Reset or minimize hop count to give packet full hops in destination mesh
- Tag packets with backbone metadata to identify backbone-originated traffic
- Prevents bridge nodes from re-forwarding backbone packets

## Loop Prevention

Critical mechanisms to prevent routing loops:

1. **Backbone transit marking**: Packets transiting backbone are tagged
2. **Seen packet cache**: Prevents re-forwarding of duplicate packets
3. **Source tracking**: Bridge nodes track which packets originated from backbone vs local mesh

**Rule**: A packet heard on local Meshtastic → forwarded to backbone → injected into remote Meshtastic must not be picked up and re-forwarded by another bridge node.

## Bridge Node Packet Flow

### Receiving from Meshtastic (Local Mesh)
```
1. Check seen cache
   → If duplicate: DROP
2. Classify packet type
   → If local-only: DROP
3. Check backbone origin flag
   → If from backbone: DROP
4. Add to seen cache
5. Determine forwarding strategy:
   - Direct message:
     * Lookup destination in location cache
     * If found: unicast to cached bridge node
     * If not found: initiate route discovery
   - Position/broadcast:
     * Controlled flood to all bridge nodes
6. Forward to backbone with metadata:
   - Original sender ID
   - Hop count
   - Backbone transit flag
```

### Receiving from Backbone
```
1. Check if destination node in local mesh cache
2. If destination is local:
   - Reset hop count for fresh mesh propagation
   - Mark packet as backbone-sourced
   - Inject into local Meshtastic mesh
3. If route discovery packet and destination known:
   - Send route reply back to requesting bridge
4. Update location cache with source node information
```

## Design Considerations

### Preventing Duplicate Injection

When multiple bridge nodes service the same mesh island:
- Only the first bridge to hear a packet forwards to backbone
- Returning packets must be injected by only one bridge to prevent duplicates
- Consider Meshcore routing to coordinate single injection point

### Timing and Latency

- Meshtastic expects relatively fast delivery
- Backbone latency must be accounted for in timeout configurations
- May require adjustment of Meshtastic retry/timeout parameters

### Encryption Handling

Decision required:
- Backbone encryption separate from Meshtastic encryption?
- Pass-through encrypted Meshtastic packets?
- Implications for packet inspection and routing

## Future Considerations

- Scalability with large numbers of bridge nodes
- Dynamic bridge node discovery and topology updates
- Quality of service for different packet types
- Metrics and monitoring for bridge health
- Fallback behavior when backbone connectivity degrades