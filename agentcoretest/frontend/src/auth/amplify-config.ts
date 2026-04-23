/**
 * AWS Amplify configuration for Cognito authentication.
 *
 * Values are injected at build time via environment variables.
 * For local dev, create a .env file in frontend/ with:
 *   VITE_COGNITO_USER_POOL_ID=us-east-1_xxxxx
 *   VITE_COGNITO_CLIENT_ID=xxxxxxxxxx
 *   VITE_API_ENDPOINT=https://xxxxx.cloudfront.net
 */

import { Amplify } from 'aws-amplify';

const userPoolId = import.meta.env.VITE_COGNITO_USER_POOL_ID ?? '';
const userPoolClientId = import.meta.env.VITE_COGNITO_CLIENT_ID ?? '';

export function configureAmplify() {
  Amplify.configure({
    Auth: {
      Cognito: {
        userPoolId,
        userPoolClientId,
      },
    },
  });
}
