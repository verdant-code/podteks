import requests
from django.conf import settings


class BufferError(Exception):
    def __init__(self, message, *, retryable=False):
        super().__init__(message)
        self.retryable = retryable


def _graphql(query, variables=None):
    if not settings.BUFFER_ENABLED:
        raise BufferError("Buffer integration is disabled.")
    if not settings.BUFFER_API_KEY:
        raise BufferError("BUFFER_API_KEY is not configured.")
    try:
        response = requests.post(
            settings.BUFFER_API_URL,
            headers={
                "Authorization": f"Bearer {settings.BUFFER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"query": query, "variables": variables or {}},
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise BufferError(f"Buffer request failed: {exc}", retryable=True) from exc
    if payload.get("errors"):
        message = "; ".join(error.get("message", "Buffer GraphQL error") for error in payload["errors"])
        raise BufferError(message)
    return payload.get("data") or {}


def resolve_x_channel():
    if settings.BUFFER_CHANNEL_ID:
        return settings.BUFFER_ORGANIZATION_ID, settings.BUFFER_CHANNEL_ID

    if settings.BUFFER_ORGANIZATION_ID:
        organization_id = settings.BUFFER_ORGANIZATION_ID
    else:
        data = _graphql("query { account { organizations { id name } } }")
        organizations = data.get("account", {}).get("organizations", [])
        if len(organizations) != 1:
            raise BufferError("Set BUFFER_ORGANIZATION_ID because Buffer has multiple organizations.")
        organization_id = organizations[0]["id"]

    data = _graphql(
        """
        query GetChannels($organizationId: OrganizationId!) {
          channels(input: { organizationId: $organizationId }) {
            id
            name
            displayName
            service
            isDisconnected
          }
        }
        """,
        {"organizationId": organization_id},
    )
    channels = data.get("channels", [])
    x_channels = [
        channel
        for channel in channels
        if str(channel.get("service", "")).lower() in {"twitter", "x"} and not channel.get("isDisconnected")
    ]
    if len(x_channels) != 1:
        raise BufferError("Set BUFFER_CHANNEL_ID because Buffer does not have exactly one connected X channel.")
    return organization_id, x_channels[0]["id"]


def build_post_text(episode):
    summary = episode.summary
    url = f"{settings.PUBLIC_SITE_URL}{episode.get_absolute_url()}"
    suffix = f"\n\nBaca selengkapnya: {url}\n\n#PodTeks #PodcastIndonesia"
    headline = summary.headline.strip()
    deck = summary.deck.strip()
    available = 275 - len(headline) - len(suffix) - 2
    if available <= 0:
        headline = headline[: max(20, 275 - len(suffix) - 3)].rstrip() + "…"
        available = 0
    deck = deck[:available].rstrip()
    return f"{headline}\n\n{deck}{suffix}" if deck else f"{headline}{suffix}"


def create_queued_post(text):
    _, channel_id = resolve_x_channel()
    data = _graphql(
        """
        mutation CreatePost($input: CreatePostInput!) {
          createPost(input: $input) {
            __typename
            ... on PostActionSuccess {
              post { id text dueAt channelId }
            }
            ... on MutationError { message }
          }
        }
        """,
        {
            "input": {
                "text": text,
                "channelId": channel_id,
                "schedulingType": "automatic",
                "mode": "shareNow",
            }
        },
    )
    result = data.get("createPost") or {}
    if result.get("__typename") != "PostActionSuccess" or not result.get("post"):
        raise BufferError(result.get("message", "Buffer tidak mengembalikan post."))
    return channel_id, result["post"]
